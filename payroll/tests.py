from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import Rank, Shift
from employees.models import Employee, PostingStint

from . import services
from .models import EmployeePay, EmployeePayHead, PayHead, PayrollRun, PayScale, PaySetting, Payslip


class PayBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.month = date(2026, 3, 1)   # 31 days
        rank = Rank.objects.first()
        shift = Shift.objects.first()
        cls.a = Employee.objects.create(name="Ali", cnic="42101-1111111-1", rank=rank, shift=shift, bps=7)
        cls.b = Employee.objects.create(name="Bilal", cnic="42101-2222222-2", rank=rank, shift=shift, bps=16)
        PostingStint.objects.create(employee=cls.a, posting_date=date(2025, 1, 1))
        # Bilal arrives on 17 March -> 15 days of the month
        PostingStint.objects.create(employee=cls.b, posting_date=date(2026, 3, 17))
        cls.pa = EmployeePay.objects.create(employee=cls.a, basic_pay=31000, payment_mode="cash")
        cls.pb = EmployeePay.objects.create(employee=cls.b, basic_pay=62000, bank_name="NBP", account_no="123")
        PayHead.objects.filter(code="HRA").update(value=45, bps_to=15)
        PayHead.objects.filter(code="CA").update(value=5000)
        PayHead.objects.filter(code="GPF").update(value=1000)

    def setUp(self):
        self.client.force_login(self.su)

    def lines(self, slip):
        return {ln.code: ln.amount for ln in slip.lines.all()}


class CalcTests(PayBase):
    def test_generate_full_and_prorated(self):
        run = PayrollRun.objects.create(month=self.month)
        self.assertEqual(services.generate(run), 2)
        a = run.payslips.get(employee=self.a)
        la = self.lines(a)
        self.assertEqual(la["BASIC"], 31000)
        self.assertEqual(la["HRA"], 13950)          # 45% of basic, BPS 7 <= 15
        self.assertEqual(la["CA"], 5000)
        self.assertEqual(la["GPF"], 1000)
        self.assertEqual(a.net, 31000 + 13950 + 5000 - 1000)

        b = run.payslips.get(employee=self.b)
        lb = self.lines(b)
        self.assertEqual(b.posted_days, 15)
        self.assertEqual(lb["BASIC"], round(62000 * 15 / 31))
        self.assertNotIn("HRA", lb)                 # BPS 16 is outside 1-15
        self.assertEqual(lb["CA"], round(5000 * 15 / 31))
        self.assertEqual(lb["GPF"], 1000)           # deductions are not prorated

    def test_overrides(self):
        hra = PayHead.objects.get(code="HRA")
        gpf = PayHead.objects.get(code="GPF")
        EmployeePayHead.objects.create(pay=self.pa, head=hra, amount=7000)
        EmployeePayHead.objects.create(pay=self.pa, head=gpf, excluded=True)
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        la = self.lines(run.payslips.get(employee=self.a))
        self.assertEqual(la["HRA"], 7000)
        self.assertNotIn("GPF", la)

    def test_unpaid_leave_and_absence(self):
        from attendance.models import AttendanceRecord
        from leaves.models import LeaveApplication, LeaveType
        from leaves import services as lsvc

        lsvc.ensure_year(2026)
        lwp = LeaveType.objects.create(name="Leave Without Pay", code="LWP", credit_method="manual",
                                       allow_negative=True)
        app = LeaveApplication(employee=self.a, leave_type=lwp, start_date=date(2026, 3, 10),
                               end_date=date(2026, 3, 12))
        app.year = lsvc.ensure_year(2026)
        app.days = 3
        app.save()
        AttendanceRecord.objects.create(employee=self.a, date=date(2026, 3, 20), status="A")
        # Marked absent on a day of approved leave: cut once (as leave), not twice.
        AttendanceRecord.objects.create(employee=self.a, date=date(2026, 3, 11), status="A")
        s = PaySetting.get()
        s.deduct_absent = True
        s.save()
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        a = run.payslips.get(employee=self.a)
        self.assertEqual(a.unpaid_leave_days, 3)
        self.assertEqual(a.absent_days, 1)
        self.assertEqual(a.payable_days, 27)
        self.assertEqual(self.lines(a)["BASIC"], round(31000 * 27 / 31))

    def test_manual_line_survives_regenerate_and_final_locks(self):
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        slip = run.payslips.get(employee=self.a)
        net = slip.net
        self.client.post(reverse("payslip_line", args=[slip.pk]), {"kind": "allowance", "name": "Arrears",
                                                                   "amount": 500})
        self.client.post(reverse("payroll_run_action", args=[run.pk]), {"action": "regenerate"})
        slip.refresh_from_db()
        self.assertEqual(slip.net, net + 500)
        self.client.post(reverse("payroll_run_action", args=[run.pk]), {"action": "finalize"})
        run.refresh_from_db()
        self.assertTrue(run.is_final)
        with self.assertRaises(ValueError):
            services.generate(run)

    def test_increment(self):
        PayScale.objects.create(bps=7, minimum=20000, increment=1500, maximum=32000)
        done, at_max, no_scale = services.apply_increment(EmployeePay.objects.all())
        self.pa.refresh_from_db()
        self.assertEqual(self.pa.basic_pay, 32000)   # capped at maximum
        self.assertEqual((done, no_scale), (1, 1))


class ViewTests(PayBase):
    def test_pages(self):
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        slip = run.payslips.first()
        for url in [reverse("payroll_home"), reverse("payroll_run", args=[run.pk]),
                    reverse("payslip_detail", args=[slip.pk]), reverse("pay_profiles"),
                    reverse("pay_profile_edit", args=[self.a.pk]), reverse("pay_heads"), reverse("pay_scales"),
                    reverse("pay_increment"), reverse("employee_detail", args=[self.a.pk]),
                    reverse("payroll_run", args=[run.pk]) + "?export=xlsx", reverse("dashboard")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_reports(self):
        from reports.registry import REPORTS

        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        for key in [k for k, r in REPORTS.items() if r.module == "payroll"]:
            r = self.client.get(reverse("report_view", args=[key]), {"year": 2026, "month": 3})
            self.assertEqual(r.status_code, 200, key)

    def test_create_run_via_form(self):
        r = self.client.post(reverse("payroll_home"), {"month": "2026-03"})
        run = PayrollRun.objects.get(month=self.month)
        self.assertRedirects(r, reverse("payroll_run", args=[run.pk]))
        self.assertEqual(run.payslips.count(), 2)

    def test_profile_edit_saves_overrides(self):
        hra = PayHead.objects.get(code="HRA")
        r = self.client.post(reverse("pay_profile_edit", args=[self.a.pk]), {
            "basic_pay": 33000, "personal_pay": 0, "on_payroll": "on", "payment_mode": "cash",
            f"h_{hra.pk}": "9000"})
        self.assertEqual(r.status_code, 302)
        self.pa.refresh_from_db()
        self.assertEqual(self.pa.basic_pay, 33000)
        self.assertEqual(self.pa.overrides.get(head=hra).amount, 9000)

    def test_privacy(self):
        viewer = User.objects.create_user("v", password="x-Strong-pass-1", role="viewer")
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        slip = run.payslips.get(employee=self.a)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse("payroll_home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("payslip_detail", args=[slip.pk])).status_code, 403)
        # the official sees own payslip only after finalization
        me = User.objects.create_user("ali", password="x-Strong-pass-1", role="employee", employee=self.a)
        self.client.force_login(me)
        self.assertEqual(self.client.get(reverse("payslip_detail", args=[slip.pk])).status_code, 403)
        services.finalize(run, self.su)
        self.assertEqual(self.client.get(reverse("payslip_detail", args=[slip.pk])).status_code, 200)
        other = run.payslips.get(employee=self.b)
        self.assertEqual(self.client.get(reverse("payslip_detail", args=[other.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("my_portal")).status_code, 200)


class PayHeadDeleteTests(PayBase):
    def test_used_head_is_not_deleted(self):
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        hra = PayHead.objects.get(code="HRA")
        r = self.client.post(reverse("pay_heads"), {"delete": hra.pk}, follow=True)
        self.assertTrue(PayHead.objects.filter(pk=hra.pk, is_active=True).exists())
        self.assertContains(r, "munsalik")

    def test_unused_head_is_deleted(self):
        h = PayHead.objects.create(name="Special Allowance", code="SPA", kind="allowance", value=100)
        self.client.post(reverse("pay_heads"), {"delete": h.pk})
        self.assertFalse(PayHead.objects.filter(pk=h.pk).exists())

    def test_payslip_shows_powered_by_footer(self):
        run = PayrollRun.objects.create(month=self.month)
        services.generate(run)
        slip = run.payslips.first()
        html = self.client.get(reverse("payslip_detail", args=[slip.pk])).content.decode()
        self.assertIn("<b><i>HRMS-FlowERP</i></b> - powered by:", html)
        self.assertIn("TechFlowMinds.com w.a: 0345 323 1545", html)
        self.assertEqual(html.count("powered by:"), 1)
