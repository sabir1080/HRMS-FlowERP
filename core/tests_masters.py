from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import Branch, Rank, Shift, Unit, WorkNature
from employees.models import Employee, PostingStint


class MasterCrudTests(TestCase):
    """Every master list: add, edit, delete; a record in use is switched off, never silently removed."""

    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.rank = Rank.objects.get(short_name="PC")
        cls.shift = Shift.objects.get(name="Night")
        cls.unit = Unit.objects.create(name="East Zone")
        cls.emp = Employee.objects.create(name="Ali Raza", cnic="42101-1234567-1", rank=cls.rank, shift=cls.shift,
                                          branch=Branch.objects.get(name="Dispatch"),
                                          work_nature=WorkNature.objects.get(name="Driver"))
        PostingStint.objects.create(employee=cls.emp, posting_date=date(2024, 1, 1), from_unit=cls.unit)

    def setUp(self):
        self.client.force_login(self.su)

    def test_add_edit_delete_unused(self):
        cases = {
            "ranks": (Rank, {"name": "Test Rank", "short_name": "TR", "sanctioned_strength": 0, "order": 50,
                             "is_active": "on"}),
            "shifts": (Shift, {"name": "Test Shift", "code": "T", "color": "#123456", "min_strength": 0,
                               "order": 9, "is_active": "on"}),
            "branches": (Branch, {"name": "Test Branch", "order": 9, "is_active": "on"}),
            "work": (WorkNature, {"name": "Test Work", "order": 9, "is_active": "on"}),
            "units": (Unit, {"name": "Test Unit", "district": "", "is_active": "on"}),
        }
        for kind, (model, data) in cases.items():
            url = reverse("master_list_kind", args=[kind])
            self.assertEqual(self.client.post(url, data).status_code, 302, kind)
            obj = model.objects.get(name=data["name"])
            edited = dict(data, name=data["name"] + " 2")
            self.client.post(f"{url}?edit={obj.pk}", edited)
            obj.refresh_from_db()
            self.assertEqual(obj.name, data["name"] + " 2", kind)
            self.client.post(url, {"delete": obj.pk})
            self.assertFalse(model.objects.filter(pk=obj.pk).exists(), kind)

    def test_in_use_is_deactivated_not_deleted(self):
        for kind, obj in [("ranks", self.rank), ("shifts", self.shift), ("branches", self.emp.branch),
                          ("work", self.emp.work_nature), ("units", self.unit)]:
            r = self.client.post(reverse("master_list_kind", args=[kind]), {"delete": obj.pk}, follow=True)
            obj.refresh_from_db()
            self.assertFalse(obj.is_active, kind)
            self.assertContains(r, "Inactive kar diya")
        self.emp.refresh_from_db()
        # The employee keeps everything it had (the shift used to be cleared silently).
        self.assertEqual(self.emp.shift, self.shift)
        self.assertEqual(self.emp.rank, self.rank)
        self.assertEqual(self.emp.stints.get().from_unit, self.unit)
        # Switched back on from Edit.
        url = reverse("master_list_kind", args=["shifts"])
        self.client.post(f"{url}?edit={self.shift.pk}", {"name": "Night", "code": "N", "color": "#4f46e5",
                                                          "min_strength": 0, "order": 3, "is_active": "on"})
        self.shift.refresh_from_db()
        self.assertTrue(self.shift.is_active)

    def test_rotation_pattern_in_use_not_deleted(self):
        from attendance.models import EmployeeRotation, RotationPattern

        p = RotationPattern.objects.create(name="Weekly", sequence="M*6,O")
        EmployeeRotation.objects.create(employee=self.emp, pattern=p, anchor_date=date(2026, 1, 5))
        self.client.post(reverse("roster_patterns"), {"delete": p.pk})
        self.assertTrue(RotationPattern.objects.filter(pk=p.pk).exists())
        self.assertTrue(EmployeeRotation.objects.filter(employee=self.emp).exists())
        free = RotationPattern.objects.create(name="Free", sequence="E*6,O")
        self.client.post(reverse("roster_patterns"), {"delete": free.pk})
        self.assertFalse(RotationPattern.objects.filter(pk=free.pk).exists())
