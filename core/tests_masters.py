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

    def test_in_use_is_not_deleted(self):
        for kind, obj in [("ranks", self.rank), ("shifts", self.shift), ("branches", self.emp.branch),
                          ("work", self.emp.work_nature), ("units", self.unit)]:
            r = self.client.post(reverse("master_list_kind", args=[kind]), {"delete": obj.pk}, follow=True)
            obj.refresh_from_db()
            self.assertTrue(obj.is_active, kind)              # untouched
            self.assertContains(r, "delete nahi ho sakta")
            self.assertContains(r, "munsalik")
        r = self.client.post(reverse("master_list_kind", args=["units"]), {"delete": self.unit.pk}, follow=True)
        self.assertContains(r, "1 posting / transfer")
        self.emp.refresh_from_db()
        # The employee keeps everything it had (the shift used to be cleared silently).
        self.assertEqual(self.emp.shift, self.shift)
        self.assertEqual(self.emp.rank, self.rank)
        self.assertEqual(self.emp.stints.get().from_unit, self.unit)
        # It can still be switched off from Edit, and back on.
        url = reverse("master_list_kind", args=["shifts"])
        data = {"name": "Night", "code": "N", "color": "#4f46e5", "min_strength": 0, "order": 3}
        self.client.post(f"{url}?edit={self.shift.pk}", data)
        self.shift.refresh_from_db()
        self.assertFalse(self.shift.is_active)
        self.client.post(f"{url}?edit={self.shift.pk}", dict(data, is_active="on"))
        self.shift.refresh_from_db()
        self.assertTrue(self.shift.is_active)

    def test_roster_days_count_as_links_for_a_shift(self):
        from attendance.models import RosterEntry

        s = Shift.objects.create(name="Spare", code="S")
        RosterEntry.objects.create(employee=self.emp, date=date(2026, 1, 1), shift=s)
        r = self.client.post(reverse("master_list_kind", args=["shifts"]), {"delete": s.pk}, follow=True)
        self.assertTrue(Shift.objects.filter(pk=s.pk).exists())
        self.assertContains(r, "1 roster entry")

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


class EmployeeDeleteTests(MasterCrudTests.__base__):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.rank = Rank.objects.get(short_name="PC")

    def setUp(self):
        self.client.force_login(self.su)

    def _emp(self, cnic):
        e = Employee.objects.create(name="Galat Entry", cnic=cnic, rank=self.rank)
        PostingStint.objects.create(employee=e, posting_date=date(2024, 1, 1))
        return e

    def test_mistaken_employee_can_be_deleted(self):
        e = self._emp("42101-9000001-1")
        r = self.client.post(reverse("employee_delete", args=[e.pk]), {"confirm_cnic": e.cnic})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Employee.objects.filter(pk=e.pk).exists())

    def test_employee_with_leave_or_login_is_kept(self):
        e = self._emp("42101-9000002-1")
        User.objects.create_user("emp1", password="x-Strong-pass-1", role="employee", employee=e)
        r = self.client.get(reverse("employee_delete", args=[e.pk]))
        self.assertContains(r, "munsalik")
        self.assertNotContains(r, "Delete permanently")
        self.client.post(reverse("employee_delete", args=[e.pk]), {"confirm_cnic": e.cnic})
        self.assertTrue(Employee.objects.filter(pk=e.pk).exists())


class StalePageTests(TestCase):
    """A form from a stale page goes back to that page with a message, not a bare 403."""

    def setUp(self):
        from django.test import Client

        self.c = Client(enforce_csrf_checks=True)
        self.u = User.objects.create_user("boss2", password="x-Strong-pass-1", role="superadmin")

    def test_stale_login_form_returns_to_login(self):
        self.c.get("/login/")
        self.c.cookies["hrms_csrftoken"] = "x" * 32   # token in the page no longer matches the cookie
        r = self.c.post("/login/", {"username": "a", "password": "b", "csrfmiddlewaretoken": "y" * 32})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/login/")
        r = self.c.get("/login/")
        self.assertContains(r, "page purana ho gaya tha")

    def test_stale_form_inside_app_returns_to_page(self):
        self.c.force_login(self.u)
        r = self.c.post("/settings/masters/", {"x": "1"}, HTTP_REFERER="http://testserver/settings/masters/?m=ranks")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "http://testserver/settings/masters/?m=ranks")
        r = self.c.post("/settings/masters/", {"x": "1"}, HTTP_REFERER="http://evil.example/")
        self.assertEqual(r["Location"], "/")
