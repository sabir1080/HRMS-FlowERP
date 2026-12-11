from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.models import Rank
from employees.models import Employee, PostingStint
from reports.registry import REPORTS

from . import services
from .models import LeaveApplication, LeaveEntry, LeaveType, LeaveYear, balance, balances_for


class LeaveBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.today = timezone.localdate()
        cls.y = cls.today.year
        cls.year = services.ensure_year(cls.y)
        cls.emp = Employee.objects.create(name="Ali Raza", cnic="42101-1234567-1", rank=Rank.objects.first())
        PostingStint.objects.create(employee=cls.emp, posting_date=date(cls.y - 3, 1, 1))
        cls.CL = LeaveType.objects.get(code="CL")
        cls.EL = LeaveType.objects.get(code="EL")
        cls.ML = LeaveType.objects.get(code="ML")
        services.run_credits(cls.year)

    def setUp(self):
        self.client.force_login(self.su)

    def make(self, lt, start, end, **kw):
        app = LeaveApplication(employee=self.emp, leave_type=lt, start_date=start, end_date=end, **kw)
        app.full_clean()
        return services.save_application(app)


class CreditTests(LeaveBase):
    def test_yearly_and_monthly_credits(self):
        self.assertEqual(balance(self.emp, self.CL), Decimal("20"))
        self.assertEqual(balance(self.emp, self.EL), Decimal(4 * self.today.month))
        self.assertEqual(balance(self.emp, self.ML), Decimal("20"))

    def test_credits_idempotent(self):
        self.assertEqual(services.run_credits(self.year), 0)


class ApplicationTests(LeaveBase):
    def test_leave_reduces_balance_and_cancel_restores(self):
        start = date(self.y, 1, 2)
        app = self.make(self.CL, start, start + timedelta(days=2))
        self.assertEqual(app.days, 3)
        self.assertEqual(balance(self.emp, self.CL), Decimal("17"))
        services.cancel_application(app, "test")
        self.assertEqual(balance(self.emp, self.CL), Decimal("20"))

    def test_max_per_application(self):
        with self.assertRaises(ValidationError):
            self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 13))

    def test_insufficient_balance_blocked(self):
        self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 11))
        with self.assertRaises(ValidationError):
            self.make(self.CL, date(self.y, 1, 15), date(self.y, 1, 25))

    def test_overlap_blocked(self):
        self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 4))
        with self.assertRaises(ValidationError):
            self.make(self.ML, date(self.y, 1, 4), date(self.y, 1, 5))

    def test_half_day(self):
        app = self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 2), half_day=True)
        self.assertEqual(app.days, Decimal("0.5"))

    def test_not_posted_blocked(self):
        other = Employee.objects.create(name="No Post", cnic="42101-1111111-1", rank=Rank.objects.first())
        app = LeaveApplication(employee=other, leave_type=self.ML, start_date=date(self.y, 1, 2),
                               end_date=date(self.y, 1, 2))
        with self.assertRaises(ValidationError):
            app.full_clean()

    def test_spanning_years_blocked(self):
        with self.assertRaises(ValidationError):
            self.make(self.EL, date(self.y, 12, 30), date(self.y + 1, 1, 2))


class ClosingTests(LeaveBase):
    def test_year_close_lapses_cl_keeps_el(self):
        past = services.ensure_year(self.y - 1)
        services.run_credits(past)
        el_before = balance(self.emp, self.EL, upto=past.end_date)
        lapses, nxt = services.close_year(past, self.su)
        past.refresh_from_db()
        self.assertFalse(past.is_open)
        self.assertEqual(LeaveEntry.objects.filter(year=past, kind="lapse", leave_type=self.CL).get().days, -20)
        self.assertFalse(LeaveEntry.objects.filter(year=past, kind="lapse", leave_type=self.EL).exists())
        self.assertEqual(balance(self.emp, self.EL, upto=past.end_date), el_before)
        # cannot add leave in a closed year
        with self.assertRaises(ValidationError):
            self.make(self.EL, date(self.y - 1, 6, 1), date(self.y - 1, 6, 2))


class MonthlyLimitTests(LeaveBase):
    def test_monthly_limit_optional(self):
        self.CL.max_per_month = Decimal("4")
        self.CL.save()
        self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 4))          # 3 days in Jan
        with self.assertRaises(ValidationError):
            self.make(self.CL, date(self.y, 1, 20), date(self.y, 1, 21))    # 3 + 2 > 4
        self.make(self.CL, date(self.y, 2, 1), date(self.y, 2, 2))          # Feb is separate
        # switch the rule off -> allowed
        from core.models import FeatureFlag
        FeatureFlag.objects.filter(key="leave_monthly_limit").update(enabled=False)
        self.make(self.CL, date(self.y, 1, 20), date(self.y, 1, 21))

    def test_spanning_months_split(self):
        from .services import days_by_month
        self.assertEqual(days_by_month(date(self.y, 1, 30), date(self.y, 2, 2)),
                         {(self.y, 1): 2, (self.y, 2): 2})


class ApprovalTests(LeaveBase):
    def setUp(self):
        super().setUp()
        from .models import ApprovalStep

        self.incharge = User.objects.create_user("incharge", password="x-Strong-pass-1", role="clerk")
        self.dsp = User.objects.create_user("dsp", password="x-Strong-pass-1", role="viewer")
        s1 = ApprovalStep.objects.create(order=1, name="In-charge")
        s1.approvers.add(self.incharge)
        s2 = ApprovalStep.objects.create(order=2, name="DSP", min_days=5)
        s2.approvers.add(self.dsp)
        self.official = User.objects.create_user("official", password="x-Strong-pass-1", role="employee",
                                                 employee=self.emp)

    def apply(self, start, end, lt=None):
        app = LeaveApplication(employee=self.emp, leave_type=lt or self.EL, start_date=start, end_date=end,
                               reason="test", status="pending")
        app.full_clean()
        return services.submit_application(app, self.official)

    def test_short_leave_one_level(self):
        app = self.apply(date(self.y, 1, 2), date(self.y, 1, 3))
        self.assertEqual(app.current_step.name, "In-charge")
        self.assertEqual(balance(self.emp, self.EL), Decimal(4 * self.today.month))  # not deducted yet
        self.assertFalse(services.can_act(self.dsp, app))
        self.assertTrue(services.approve(app, self.incharge, "ok"))
        app.refresh_from_db()
        self.assertEqual(app.status, "approved")
        self.assertEqual(balance(self.emp, self.EL), Decimal(4 * self.today.month - 2))

    def test_long_leave_two_levels_and_reject(self):
        app = self.apply(date(self.y, 1, 2), date(self.y, 1, 7))
        self.assertFalse(services.approve(app, self.incharge))
        app.refresh_from_db()
        self.assertEqual(app.current_step.name, "DSP")
        services.reject(app, self.dsp, "Nafri kam hai")
        app.refresh_from_db()
        self.assertEqual(app.status, "rejected")
        self.assertEqual(balance(self.emp, self.EL), Decimal(4 * self.today.month))

    def test_pending_reserves_balance_and_blocks_overlap(self):
        self.apply(date(self.y, 1, 2), date(self.y, 1, 3), lt=self.CL)
        with self.assertRaises(ValidationError):
            self.apply(date(self.y, 1, 3), date(self.y, 1, 4), lt=self.CL)

    def test_self_service_portal(self):
        self.client.force_login(self.official)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)
        self.assertEqual(self.client.get(reverse("my_portal")).status_code, 200)
        self.assertEqual(self.client.get(reverse("employee_list")).status_code, 403)
        r = self.client.post(reverse("my_leave_apply"), {"leave_type": self.CL.pk, "start_date": f"{self.y}-01-05",
                                                         "end_date": f"{self.y}-01-05", "reason": "Kaam"})
        self.assertEqual(r.status_code, 302, r.content[:3000])
        app = LeaveApplication.objects.get(employee=self.emp)
        self.assertEqual(app.status, "pending")
        # approver inbox
        self.client.force_login(self.incharge)
        self.assertContains(self.client.get(reverse("leave_approvals")), self.emp.name)
        r = self.client.post(reverse("leave_detail", args=[app.pk]), {"decision": "approve"})
        self.assertEqual(r.status_code, 302)
        app.refresh_from_db()
        self.assertEqual(app.status, "approved")


class LeaveViewTests(LeaveBase):
    def test_pages(self):
        app = self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 3))
        for name, args in [("leave_home", []), ("leave_list", []), ("leave_create", []), ("leave_balances", []),
                           ("leave_card", [self.emp.pk]), ("leave_opening", []), ("leave_adjust", []),
                           ("leave_types", []), ("leave_years", []), ("leave_year_close", [self.year.pk]),
                           ("leave_update", [app.pk]), ("leave_cancel", [app.pk]), ("dashboard", []),
                           ("employee_detail", [self.emp.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
        r = self.client.get(reverse("leave_balance_api") + f"?employee={self.emp.pk}")
        # Maternity is not offered for a male employee; Paternity is.
        self.assertEqual([b["code"] for b in r.json()["balances"]], ["CL", "EL", "ML", "PAT"])

    def test_leave_reports(self):
        for key, rep in REPORTS.items():
            if rep.module != "leave":
                continue
            url = reverse("report_view", args=[key])
            self.assertEqual(self.client.get(url + f"?employee={self.emp.pk}").status_code, 200, key)
            self.assertEqual(self.client.get(url + f"?employee={self.emp.pk}&export=xlsx").status_code, 200, key)

    def test_create_via_form(self):
        r = self.client.post(reverse("leave_create"), {
            "employee": self.emp.pk, "leave_type": self.CL.pk, "start_date": f"{self.y}-01-05",
            "end_date": f"{self.y}-01-06", "order_no": "123/E-I", "submit_as": "approved"})
        self.assertEqual(r.status_code, 302, r.content[:3000])
        self.assertEqual(balance(self.emp, self.CL), Decimal("18"))

    def test_opening_balance(self):
        r = self.client.post(reverse("leave_opening"), {f"ob_{self.emp.pk}_{self.EL.pk}": "150"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(balance(self.emp, self.EL), Decimal(150 + 4 * self.today.month))

    def test_module_switch_off(self):
        self.client.post(reverse("feature_control"), {"key": "leave", "enabled": "0"})
        self.assertEqual(self.client.get(reverse("leave_home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("employee_detail", args=[self.emp.pk])).status_code, 200)


class LeaveTypeDeleteTests(LeaveBase):
    def test_type_with_history_is_not_deleted(self):
        self.assertTrue(self.CL.entries.exists())
        r = self.client.post(reverse("leave_types"), {"delete": self.CL.pk}, follow=True)
        self.assertTrue(LeaveType.objects.filter(pk=self.CL.pk, is_active=True).exists())
        self.assertContains(r, "munsalik")
        self.assertContains(r, "leave ledger")

    def test_unused_type_is_deleted(self):
        t = LeaveType.objects.create(name="Study Leave", code="SL", credit_method="manual")
        self.client.post(reverse("leave_types"), {"delete": t.pk})
        self.assertFalse(LeaveType.objects.filter(pk=t.pk).exists())


class MaternityTests(LeaveBase):
    def test_maternity_for_female_only(self):
        from django.core.exceptions import ValidationError

        mat = LeaveType.objects.get(code="MAT")
        self.assertEqual(mat.gender, "F")
        her = Employee.objects.create(name="Sana Bibi", cnic="42101-3333333-2", rank=Rank.objects.first(),
                                      gender="F")
        PostingStint.objects.create(employee=her, posting_date=date(self.y - 2, 1, 1))
        services.run_credits(self.year)
        self.assertEqual(balance(her, mat), Decimal("90"))
        self.assertEqual(balance(self.emp, mat), Decimal("0"))      # male: no credit
        with self.assertRaises(ValidationError):
            self.make(mat, date(self.y, 1, 2), date(self.y, 1, 5))  # self.emp is male


    def test_paternity_for_male_only(self):
        from django.core.exceptions import ValidationError

        pat = LeaveType.objects.get(code="PAT")
        self.assertEqual(balance(self.emp, pat), Decimal("30"))
        app = self.make(pat, date(self.y, 1, 2), date(self.y, 1, 8))
        self.assertEqual(balance(self.emp, pat), Decimal("23"))
        her = Employee.objects.create(name="Sana Bibi", cnic="42101-3333334-2", rank=Rank.objects.first(),
                                      gender="F")
        PostingStint.objects.create(employee=her, posting_date=date(self.y - 2, 1, 1))
        app = LeaveApplication(employee=her, leave_type=pat, start_date=date(self.y, 1, 2),
                               end_date=date(self.y, 1, 3))
        with self.assertRaises(ValidationError):
            app.full_clean()
            services.save_application(app)


class ApprovalStepDeleteTests(LeaveBase):
    def test_delete_rules(self):
        from .models import ApprovalAction, ApprovalStep

        url = reverse("leave_approval_steps")
        free = ApprovalStep.objects.create(order=1, name="Unused")
        self.client.post(url, {"delete": free.pk})
        self.assertFalse(ApprovalStep.objects.filter(pk=free.pk).exists())

        step = ApprovalStep.objects.create(order=1, name="In-charge")
        app = self.make(self.CL, date(self.y, 1, 2), date(self.y, 1, 2))
        app.status, app.current_step = LeaveApplication.Status.PENDING, step
        app.save()
        self.client.post(url, {"delete": step.pk})
        self.assertTrue(ApprovalStep.objects.filter(pk=step.pk, is_active=True).exists())  # request waiting

        app.status, app.current_step = LeaveApplication.Status.APPROVED, None
        app.save()
        ApprovalAction.objects.create(application=app, step=step, step_name=step.name, action="approve")
        r = self.client.post(url, {"delete": step.pk}, follow=True)
        self.assertTrue(ApprovalStep.objects.filter(pk=step.pk, is_active=True).exists())  # history
        self.assertContains(r, "munsalik")


class YearEdgeTests(LeaveBase):
    """Bugs found in the business-logic review."""

    def test_cannot_close_year_with_pending_requests(self):
        from unittest import mock

        from django.core.exceptions import ValidationError

        app = LeaveApplication(employee=self.emp, leave_type=self.CL, start_date=date(self.y, 1, 5),
                               end_date=date(self.y, 1, 5))
        app.full_clean()
        services.submit_application(app, self.su)
        with mock.patch("django.utils.timezone.localdate", return_value=date(self.y + 1, 1, 2)):
            with self.assertRaises(ValidationError):
                services.close_year(self.year, self.su)
        self.year.refresh_from_db()
        self.assertTrue(self.year.is_open)

    def test_new_year_does_not_double_casual_leave_before_closing(self):
        from unittest import mock

        from django.core.exceptions import ValidationError

        later = date(self.y + 1, 1, 10)
        with mock.patch("django.utils.timezone.localdate", return_value=later):
            nxt = services.ensure_year(self.y + 1)
            services.run_credits(nxt)
            # 2026 still open: its 20 unused CL days would lapse, so only the new 20 are available.
            self.assertEqual(balance(self.emp, self.CL), Decimal("20"))
            self.assertEqual(balances_for(self.emp)[self.CL.pk], Decimal("20"))
            # EL carries forward: nothing is taken away.
            self.assertEqual(balance(self.emp, self.EL), Decimal(4 * self.today.month + 4))
            # A late entry for last December still sees last year's balance, not the new year's credit.
            old = LeaveApplication(employee=self.emp, leave_type=self.CL, start_date=date(self.y, 12, 1),
                                   end_date=date(self.y, 12, 10))
            old.full_clean()
            services.save_application(old)
            self.assertEqual(balance(self.emp, self.CL, upto=date(self.y, 12, 31)), Decimal("10"))
            # The new year allows its own 20 days and no more.
            big = LeaveApplication(employee=self.emp, leave_type=self.CL, start_date=date(self.y + 1, 1, 12),
                                   end_date=date(self.y + 1, 1, 21))
            big.full_clean()
            services.save_application(big)
            more = LeaveApplication(employee=self.emp, leave_type=self.CL, start_date=date(self.y + 1, 2, 2),
                                    end_date=date(self.y + 1, 2, 12))
            with self.assertRaises(ValidationError):
                more.full_clean()
            # After closing, the numbers stay the same.
            services.close_year(self.year, self.su)
            self.assertEqual(balance(self.emp, self.CL), Decimal("10"))

    def test_transfer_cannot_cut_through_a_recorded_leave(self):
        from django.core.exceptions import ValidationError

        start = date(self.y, 1, 2)
        self.make(self.CL, start, start + timedelta(days=4))
        st = self.emp.stints.get(transfer_date__isnull=True)
        st.transfer_date, st.transfer_reason = start + timedelta(days=1), "transfer"
        with self.assertRaises(ValidationError):
            st.full_clean()
        st.transfer_date = start + timedelta(days=4)                 # last day of the leave is fine
        st.full_clean()

    def test_posting_with_leave_cannot_be_deleted(self):
        start = date(self.y, 1, 2)
        self.make(self.CL, start, start)
        st = self.emp.stints.get(transfer_date__isnull=True)
        r = self.client.post(reverse("stint_delete", args=[st.pk]), follow=True)
        self.assertTrue(self.emp.stints.filter(pk=st.pk).exists())
        self.assertContains(r, "delete nahi ho sakti")
