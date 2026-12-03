from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import Branch, Designation, FeatureFlag, Rank, Shift, Unit
from reports.registry import REPORTS

from .models import ContactHistory, Employee, PostingStint


class BaseCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.viewer = User.objects.create_user("viewer", password="x-Strong-pass-1", role="viewer")
        cls.rank = Rank.objects.get(short_name="PC")
        cls.shift = Shift.objects.get(name="Night")
        cls.emp = Employee.objects.create(name="Ali Raza", cnic="42101-1234567-1", rank=cls.rank, shift=cls.shift,
                                          mobile="0300-1234567", date_of_birth=date(1966, 3, 1))
        cls.stint = PostingStint.objects.create(employee=cls.emp, posting_date=date(2021, 3, 1),
                                                transfer_date=date(2023, 8, 15), transfer_reason="transfer")
        PostingStint.objects.create(employee=cls.emp, posting_date=date(2024, 1, 10))

    def setUp(self):
        self.client.force_login(self.su)


class PostingRulesTests(BaseCase):
    def test_overlap_rejected(self):
        s = PostingStint(employee=self.emp, posting_date=date(2022, 1, 1), transfer_date=date(2022, 6, 1),
                         transfer_reason="transfer")
        with self.assertRaises(ValidationError):
            s.full_clean()

    def test_second_open_posting_rejected(self):
        s = PostingStint(employee=self.emp, posting_date=date(2025, 1, 1))
        with self.assertRaises(ValidationError):
            s.full_clean()

    def test_gap_posting_allowed(self):
        s = PostingStint(employee=self.emp, posting_date=date(2023, 9, 1), transfer_date=date(2023, 12, 1),
                         transfer_reason="attachment")
        s.full_clean()

    def test_strength_on_date(self):
        self.assertEqual(Employee.objects.posted_on(date(2022, 1, 1)).count(), 1)
        self.assertEqual(Employee.objects.posted_on(date(2023, 10, 1)).count(), 0)
        self.assertEqual(Employee.objects.posted().count(), 1)

    def test_mobile_history(self):
        self.emp.mobile = "0311-7654321"
        self.emp.save()
        self.assertEqual(ContactHistory.objects.filter(employee=self.emp).count(), 1)


class ViewTests(BaseCase):
    def test_pages_render(self):
        for name, args in [("dashboard", []), ("employee_list", []), ("employee_create", []),
                           ("employee_detail", [self.emp.pk]), ("employee_update", [self.emp.pk]),
                           ("stint_transfer", [self.emp.pk]), ("stint_edit", [self.stint.pk]),
                           ("feature_control", []), ("master_list", []), ("site_settings", []),
                           ("audit_log", []), ("user_list", []), ("user_create", []), ("report_index", [])]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 200, name)

    def test_all_reports_render_and_export(self):
        for key in REPORTS:
            r = self.client.get(reverse("report_view", args=[key]))
            self.assertEqual(r.status_code, 200, key)
            r = self.client.get(reverse("report_view", args=[key]) + "?export=xlsx")
            self.assertEqual(r.status_code, 200, key)
            self.assertIn("spreadsheetml", r["Content-Type"])

    def test_create_employee_with_posting(self):
        r = self.client.post(reverse("employee_create"), {
            "name": "usman  khan", "cnic": "4210198765432", "rank": self.rank.pk, "gender": "M",
            "mobile": "03001112222", "service_status": "active",
            "post-posting_date": "2025-02-01", "post-new_from_unit": "PS Saddar",
        })
        self.assertEqual(r.status_code, 302, r.content[:2000])
        e = Employee.objects.get(cnic="42101-9876543-2")
        self.assertEqual(e.name, "Usman Khan")
        self.assertEqual(e.mobile, "0300-1112222")
        self.assertTrue(e.posted_now)
        self.assertEqual(e.stints.get().from_unit.name, "PS Saddar")

    def test_transfer_then_repost(self):
        r = self.client.post(reverse("stint_transfer", args=[self.emp.pk]), {
            "transfer_date": date.today().isoformat(), "transfer_reason": "transfer", "new_to_unit": "SSU"})
        self.assertEqual(r.status_code, 302)
        self.emp.refresh_from_db()
        self.assertFalse(self.emp.stints.filter(transfer_date__isnull=True).exists())
        self.assertTrue(Unit.objects.filter(name="SSU").exists())
        r = self.client.post(reverse("stint_create", args=[self.emp.pk]), {"posting_date": date.today().isoformat()})
        self.assertEqual(r.status_code, 200)  # same day as departure -> overlap error shown

    def test_retirement_sets_status(self):
        self.client.post(reverse("stint_transfer", args=[self.emp.pk]), {
            "transfer_date": date.today().isoformat(), "transfer_reason": "retirement"})
        self.emp.refresh_from_db()
        self.assertEqual(self.emp.service_status, "retired")

    def test_feature_switch_blocks_module(self):
        self.client.post(reverse("feature_control"), {"key": "employees", "enabled": "0"})
        self.assertFalse(FeatureFlag.objects.get(key="employees").enabled)
        r = self.client.get(reverse("employee_list"))
        self.assertEqual(r.status_code, 403)

    def test_planned_module_cannot_be_enabled(self):
        from core.features import sync_feature_flags
        from core.registry import FEATURES, register_planned_module

        register_planned_module("biometric_demo", "Biometric (demo)", "Planned module used by this test.", 99)
        try:
            sync_feature_flags()
            self.client.post(reverse("feature_control"), {"key": "biometric_demo", "enabled": "1"})
            self.assertFalse(FeatureFlag.objects.get(key="biometric_demo").enabled)
        finally:
            FEATURES.pop("biometric_demo", None)

    def test_viewer_cannot_edit(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse("employee_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("employee_create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("feature_control")).status_code, 403)

    def test_media_requires_login(self):
        self.client.logout()
        r = self.client.get("/media/employees/photos/x.jpg")
        self.assertEqual(r.status_code, 302)


class BranchDesignationTests(BaseCase):
    def test_branch_designation_shown_and_filtered(self):
        admin = Branch.objects.get(name="Admin Branch")
        ops = Branch.objects.get(name="Operation Branch")
        si = Rank.objects.get(short_name="SI")
        ali = Employee.objects.create(name="Ali Ahmed", cnic="42101-1111111-1", rank=si, branch=admin,
                                      designation=Designation.objects.get(name="Incharge"))
        nadia = Employee.objects.create(name="Nadia", cnic="42101-2222222-2", rank=self.rank, branch=ops,
                                        designation=Designation.objects.get(name="Call Operator"), gender="F")
        self.assertEqual(ali.posting_title, "Incharge, Admin Branch")

        r = self.client.get(reverse("employee_list"), {"posting": "all", "branch": ops.pk})
        self.assertContains(r, "Nadia")
        self.assertContains(r, "Call Operator")
        self.assertNotContains(r, "Ali Ahmed")

        r = self.client.get(reverse("employee_detail", args=[ali.pk]))
        self.assertContains(r, "Incharge")
        self.assertContains(r, "Sub-Inspector")

        r = self.client.get(reverse("employee_list"), {"posting": "all", "export": "xlsx"})
        self.assertEqual(r.status_code, 200)

        for e in (ali, nadia):
            PostingStint.objects.create(employee=e, posting_date=date(2024, 1, 1))
        r = self.client.get(reverse("report_view", args=["branch_list"]), {"branch": admin.pk})
        self.assertContains(r, "Ali Ahmed")
        self.assertNotContains(r, "Nadia")

    def test_master_pages(self):
        for kind in ("branches", "designations"):
            self.assertEqual(self.client.get(reverse("master_list_kind", args=[kind])).status_code, 200)
        r = self.client.post(reverse("master_list_kind", args=["designations"]),
                             {"name": "Test Designation", "order": 9, "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Designation.objects.filter(name="Test Designation").exists())

    def test_form_saves_branch_designation(self):
        r = self.client.get(reverse("employee_create"))
        self.assertContains(r, 'name="branch"')
        self.assertContains(r, 'name="designation"')
        self.assertContains(r, 'name="new_designation"')

    def test_new_designation_typed_in_employee_form(self):
        r = self.client.post(reverse("employee_create"), {
            "name": "Bilal Khan", "cnic": "42101-3333333-3", "rank": self.rank.pk, "gender": "M",
            "service_status": "active", "branch": Branch.objects.get(name="Security Branch").pk,
            "new_designation": "  gate   guard ", "post-posting_date": "2024-01-01"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        emp = Employee.objects.get(cnic="42101-3333333-3")
        self.assertEqual(emp.designation.name, "Gate Guard")
        # typing an existing name reuses it instead of making a duplicate
        r = self.client.post(reverse("employee_update", args=[emp.pk]), {
            "name": "Bilal Khan", "cnic": "42101-3333333-3", "rank": self.rank.pk, "gender": "M",
            "service_status": "active", "new_designation": "ELECTRICIAN"})
        self.assertEqual(r.status_code, 302)
        emp.refresh_from_db()
        self.assertEqual(emp.designation.name, "Electrician")
        self.assertEqual(Designation.objects.filter(name__iexact="electrician").count(), 1)

    def test_new_branch_typed_in_employee_form(self):
        data = {"name": "Sana", "cnic": "42101-4444444-4", "rank": self.rank.pk, "gender": "F",
                "service_status": "active", "new_branch": " welfare ", "post-posting_date": "2024-01-01"}
        self.assertEqual(self.client.post(reverse("employee_create"), data).status_code, 302)
        emp = Employee.objects.get(cnic="42101-4444444-4")
        self.assertEqual(emp.branch.name, "Welfare Branch")
        # existing branch typed without the word "branch" is reused, no duplicate
        data.update(new_branch="security")
        self.assertEqual(self.client.post(reverse("employee_update", args=[emp.pk]), data).status_code, 302)
        emp.refresh_from_db()
        self.assertEqual(emp.branch.name, "Security Branch")
        self.assertEqual(Branch.objects.filter(name__iexact="security branch").count(), 1)


class BranchMasterTests(TestCase):
    def test_police15_branches_seeded(self):
        self.assertEqual(list(Branch.objects.filter(is_active=True).values_list("name", flat=True)),
                         ["Admin Branch", "Operation Branch", "Reader Branch", "Training Branch",
                          "Deployment Branch", "Security Branch"])

    def test_designations_seeded(self):
        names = set(Designation.objects.filter(is_active=True).values_list("name", flat=True))
        for n in ("Incharge", "Operator", "Ardali (Orderly)", "Khakroob (Sweeper)", "Generator Operator",
                  "Electrician"):
            self.assertIn(n, names)
