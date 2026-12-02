from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import FeatureFlag, Rank, Shift, Unit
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
