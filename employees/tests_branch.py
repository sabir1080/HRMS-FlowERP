from django.urls import reverse

from core.models import Branch, WorkNature

from .models import Employee
from .tests import BaseCase


class BranchWorkNatureTests(BaseCase):
    def test_seeded_lists(self):
        self.assertTrue(Branch.objects.filter(name="DSP Office").exists())
        self.assertTrue(WorkNature.objects.filter(name="Orderly").exists())

    def test_create_employee_with_branch_and_work(self):
        branch = Branch.objects.get(name="DSP Office")
        work = WorkNature.objects.get(name="Orderly")
        r = self.client.post(reverse("employee_create"), {
            "name": "Orderly One", "cnic": "42101-5555555-1", "rank": self.rank.pk, "gender": "M",
            "service_status": "active", "branch": branch.pk, "work_nature": work.pk, "shift": self.shift.pk,
            "post-posting_date": "2025-02-01",
        })
        self.assertEqual(r.status_code, 302, r.content[:2000])
        e = Employee.objects.get(cnic="42101-5555555-1")
        self.assertEqual((e.branch, e.work_nature), (branch, work))
        r = self.client.get(reverse("employee_detail", args=[e.pk]))
        self.assertContains(r, "DSP Office")
        self.assertContains(r, "Orderly")

    def test_list_filter_and_export(self):
        branch = Branch.objects.get(name="Calling Center")
        self.emp.branch = branch
        self.emp.save()
        other = Branch.objects.get(name="Dispatch")
        r = self.client.get(reverse("employee_list"), {"branch": branch.pk})
        self.assertContains(r, "Ali Raza")
        r = self.client.get(reverse("employee_list"), {"branch": other.pk})
        self.assertNotContains(r, "Ali Raza")
        r = self.client.get(reverse("employee_list"), {"export": "xlsx"})
        self.assertEqual(r.status_code, 200)

    def test_branch_report(self):
        self.emp.branch = Branch.objects.get(name="Calling Center")
        self.emp.save()
        r = self.client.get(reverse("report_view", args=["branch_list"]))
        self.assertContains(r, "Calling Center")
        self.assertContains(r, "Ali Raza")

    def test_master_crud_and_in_use_protection(self):
        url = reverse("master_list_kind", args=["branches"])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("master_list_kind", args=["work"])).status_code, 200)
        self.client.post(url, {"name": "Control Room", "order": 9, "is_active": "on"})
        new = Branch.objects.get(name="Control Room")
        self.client.post(url, {"delete": new.pk})
        self.assertFalse(Branch.objects.filter(pk=new.pk).exists())
        used = Branch.objects.get(name="DSP Office")
        self.emp.branch = used
        self.emp.save()
        self.client.post(url, {"delete": used.pk})
        self.assertTrue(Branch.objects.filter(pk=used.pk).exists())
        self.emp.refresh_from_db()
        self.assertEqual(self.emp.branch, used)

    def test_inactive_choice_kept_on_edit(self):
        used = Branch.objects.get(name="Office / Admin")
        self.emp.branch = used
        self.emp.save()
        used.is_active = False
        used.save()
        r = self.client.get(reverse("employee_update", args=[self.emp.pk]))
        self.assertContains(r, "Office / Admin")
        r = self.client.get(reverse("employee_create"))
        self.assertNotContains(r, "Office / Admin")


class ContactAndDeputedFromTests(BaseCase):
    def _post(self, **extra):
        data = {"name": "Contact Test", "cnic": "42101-7777777-1", "rank": self.rank.pk, "gender": "M",
                "service_status": "active", "mobile": "03001234567", "post-posting_date": "2025-02-01",
                "post-new_from_unit": "East Zone"}
        data.update(extra)
        return self.client.post(reverse("employee_create"), data)

    def test_contact_2_accepts_landline_and_mobile(self):
        r = self._post(alternate_mobile="021 34567890")
        self.assertEqual(r.status_code, 302, r.content[:2000])
        e = Employee.objects.get(cnic="42101-7777777-1")
        self.assertEqual(e.alternate_mobile, "021-34567890")
        r = self.client.get(reverse("employee_detail", args=[e.pk]))
        self.assertContains(r, "Contact 2")
        self.assertContains(r, "021-34567890")

    def test_contact_2_rejects_rubbish(self):
        r = self._post(alternate_mobile="12ab")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Employee.objects.filter(cnic="42101-7777777-1").exists())

    def test_deputed_from_shown_and_filtered(self):
        self.assertEqual(self._post().status_code, 302)
        e = Employee.objects.get(cnic="42101-7777777-1")
        self.assertEqual(e.deputed_from, "East Zone")
        self.assertContains(self.client.get(reverse("employee_detail", args=[e.pk])), "East Zone")
        unit = e.stints.get().from_unit
        r = self.client.get(reverse("employee_list"), {"deputed_from": unit.pk})
        self.assertContains(r, "Contact Test")
        self.assertNotContains(r, "Ali Raza")
        self.assertContains(r, "Unit: East Zone")
        r = self.client.get(reverse("employee_list"), {"export": "xlsx"})
        self.assertEqual(r.status_code, 200)


class JoiningDateTests(BaseCase):
    def test_police15_joining_date_shown(self):
        r = self.client.get(reverse("employee_detail", args=[self.emp.pk]))
        self.assertContains(r, "Police-15 joining date")
        self.assertContains(r, "10-01-2024")
        r = self.client.get(reverse("employee_list"))
        self.assertContains(r, "Joined 10-01-2024")
        for key in ("branch_list", "shift_list"):
            r = self.client.get(reverse("report_view", args=[key]))
            self.assertContains(r, "Police-15 Joining Date")
            self.assertContains(r, "10-01-2024")
        r = self.client.get(reverse("employee_create"))
        self.assertContains(r, "Police-15 joining date")


class LoginFollowsPostingTests(BaseCase):
    """A linked login is switched off on transfer and back on at a new posting."""

    def _transfer(self, emp, on=None):
        from datetime import date as _d, timedelta

        on = on or _d.today() - timedelta(days=1)
        return self.client.post(reverse("stint_transfer", args=[emp.pk]), {
            "transfer_date": on.isoformat(), "transfer_reason": "transfer", "new_to_unit": "SSU"}, follow=True)

    def test_transfer_disables_and_new_posting_restores(self):
        from datetime import date as _d

        from accounts.models import User

        u = User.objects.create_user("ali", password="x-Strong-pass-1", role="employee", employee=self.emp)
        r = self._transfer(self.emp)
        self.assertContains(r, "login band kar diya gaya")
        u.refresh_from_db()
        self.assertFalse(u.is_active)
        self.assertTrue(u.disabled_by_transfer)
        self.assertFalse(self.client.login(username="ali", password="x-Strong-pass-1"))
        self.client.force_login(self.su)
        self.assertContains(self.client.get(reverse("user_list")), "Transfer ki wajah se")

        r = self.client.post(reverse("stint_create", args=[self.emp.pk]), {"posting_date": _d.today().isoformat()},
                             follow=True)
        self.assertContains(r, "dobara chalu")
        u.refresh_from_db()
        self.assertTrue(u.is_active)
        self.assertFalse(u.disabled_by_transfer)
        self.assertTrue(self.client.login(username="ali", password="x-Strong-pass-1"))

    def test_hand_disabled_login_stays_off(self):
        from datetime import date as _d

        from accounts.models import User

        u = User.objects.create_user("ali2", password="x-Strong-pass-1", role="employee", employee=self.emp,
                                     is_active=False)
        self._transfer(self.emp)
        u.refresh_from_db()
        self.assertFalse(u.disabled_by_transfer)          # it was off already, not by this rule
        self.client.post(reverse("stint_create", args=[self.emp.pk]), {"posting_date": _d.today().isoformat()})
        u.refresh_from_db()
        self.assertFalse(u.is_active)

    def test_only_super_admin_is_never_locked_out(self):
        from accounts.models import User

        User.objects.filter(pk=self.su.pk).update(role="admin")   # leave one super admin: the linked one
        boss = User.objects.create_user("chief", password="x-Strong-pass-1", role="superadmin", employee=self.emp)
        self.client.force_login(boss)
        r = self._transfer(self.emp)
        boss.refresh_from_db()
        self.assertTrue(boss.is_active)
        self.assertContains(r, "akela Super Admin")
