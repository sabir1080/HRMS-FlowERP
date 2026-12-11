import json
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.models import Rank, Shift
from employees.models import Employee, PostingStint
from reports.registry import REPORTS

from . import services
from .models import AttendanceRecord, EmployeeRotation, RosterEntry, RotationPattern, expand_sequence


class AttBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.M = Shift.objects.get(code="M")
        cls.N = Shift.objects.get(code="N")
        cls.M.min_strength = 2
        cls.M.save()
        cls.today = timezone.localdate()
        rank = Rank.objects.first()
        cls.a = Employee.objects.create(name="Ali", cnic="42101-1111111-1", rank=rank, shift=cls.M)
        cls.b = Employee.objects.create(name="Bilal", cnic="42101-2222222-2", rank=rank, shift=cls.N)
        for e in (cls.a, cls.b):
            PostingStint.objects.create(employee=e, posting_date=cls.today - timedelta(days=400))

    def setUp(self):
        self.client.force_login(self.su)


class RosterTests(AttBase):
    def test_expand(self):
        self.assertEqual(expand_sequence("M*2, O, n"), ["M", "M", "O", "N"])
        p = RotationPattern(name="x", sequence="M*2, Z")
        with self.assertRaises(ValidationError):
            p.full_clean()

    def test_generate_fixed_and_rotation(self):
        p = RotationPattern.objects.create(name="r", sequence="M, N, O")
        EmployeeRotation.objects.create(employee=self.b, pattern=p, anchor_date=self.today)
        start, end = self.today, self.today + timedelta(days=2)
        created, _ = services.generate_roster(start, end)
        self.assertEqual(created, 6)
        codes = [RosterEntry.objects.get(employee=self.b, date=start + timedelta(days=i)).code for i in range(3)]
        self.assertEqual(codes, ["M", "N", "O"])
        self.assertEqual(RosterEntry.objects.get(employee=self.a, date=start).code, "M")
        # manual edit survives regeneration
        r = RosterEntry.objects.get(employee=self.a, date=start)
        r.shift, r.manual = self.N, True
        r.save()
        services.generate_roster(start, end)
        self.assertEqual(RosterEntry.objects.get(employee=self.a, date=start).shift, self.N)

    def test_strength_shortage(self):
        summary, _ = services.strength_summary(self.today)
        m = next(s for s in summary if s["shift"] == self.M)
        self.assertEqual(m["planned"], 1)
        self.assertTrue(m["short"])  # min 2, only 1


class AttendanceViewTests(AttBase):
    def test_pages(self):
        for name, args in [("attendance_home", []), ("roll_call", [self.M.pk]), ("roster_month", []),
                           ("roster_patterns", []), ("roster_assign", []), ("dashboard", []),
                           ("employee_detail", [self.a.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)

    def test_roll_call_saves(self):
        url = reverse("roll_call", args=[self.M.pk]) + f"?date={self.today:%Y-%m-%d}"
        r = self.client.post(url, {"date": f"{self.today:%Y-%m-%d}", f"s_{self.a.pk}": "L", f"t_{self.a.pk}": "06:40"})
        self.assertEqual(r.status_code, 302)
        rec = AttendanceRecord.objects.get(employee=self.a, date=self.today)
        self.assertEqual(rec.status, "L")
        self.assertEqual(rec.time_in.hour, 6)

    def test_roster_generate_and_cell(self):
        self.client.post(reverse("roster_generate"), {"month": f"{self.today:%Y-%m}"})
        self.assertTrue(RosterEntry.objects.filter(employee=self.a).exists())
        r = self.client.post(reverse("roster_cell"), json.dumps({"employee": self.a.pk, "date": self.today.isoformat(),
                                                                "code": "O"}), content_type="application/json")
        self.assertTrue(r.json()["ok"])
        self.assertTrue(RosterEntry.objects.get(employee=self.a, date=self.today).is_off)

    def test_reports(self):
        AttendanceRecord.objects.create(employee=self.a, date=self.today, shift=self.M, status="A")
        for key, rep in REPORTS.items():
            if rep.module not in ("attendance", "roster"):
                continue
            url = reverse("report_view", args=[key])
            self.assertEqual(self.client.get(url).status_code, 200, key)
            self.assertEqual(self.client.get(url + "?export=xlsx").status_code, 200, key)

    def test_viewer_cannot_mark(self):
        v = User.objects.create_user("v", password="x-Strong-pass-1", role="viewer")
        self.client.force_login(v)
        self.assertEqual(self.client.get(reverse("attendance_home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("roll_call", args=[self.M.pk])).status_code, 403)


class RosterPeriodBranchTests(TestCase):
    """Weekly / monthly roster and the branch filter."""

    @classmethod
    def setUpTestData(cls):
        from datetime import date as _date

        from core.features import sync_feature_flags
        from core.models import Branch, Rank, Shift
        from employees.models import Employee, PostingStint

        sync_feature_flags()
        cls.su = User.objects.create_user("boss2", password="x-Strong-pass-1", role="superadmin")
        rank = Rank.objects.get(short_name="PC")
        cls.M = Shift.objects.get(name="Morning")
        cls.cc = Branch.objects.get(name="Calling Center")
        cls.dsp = Branch.objects.get(name="DSP Office")
        cls.a = Employee.objects.create(name="Caller A", cnic="42101-2000001-1", rank=rank, shift=cls.M, branch=cls.cc)
        cls.b = Employee.objects.create(name="Orderly B", cnic="42101-2000002-1", rank=rank, shift=cls.M,
                                        branch=cls.dsp)
        for e in (cls.a, cls.b):
            PostingStint.objects.create(employee=e, posting_date=_date(2020, 1, 1))

    def setUp(self):
        self.client.force_login(self.su)

    def test_weekly_view_shows_seven_days_from_monday(self):
        r = self.client.get(reverse("roster_month"), {"view": "week", "week": "2026-12-10"})  # a Thursday
        self.assertEqual(r.status_code, 200)
        days = r.context["days"]
        self.assertEqual(len(days), 7)
        self.assertEqual(days[0].isoformat(), "2026-12-07")
        self.assertEqual(days[0].weekday(), 0)

    def test_branch_filter(self):
        r = self.client.get(reverse("roster_month"), {"branch": self.cc.pk})
        self.assertContains(r, "Caller A")
        self.assertNotContains(r, "Orderly B")

    def test_weekly_generate_only_for_branch(self):
        from .models import RosterEntry

        r = self.client.post(reverse("roster_generate"), {"view": "week", "week": "2026-12-10",
                                                          "branch": self.cc.pk})
        self.assertEqual(r.status_code, 302)
        self.assertIn("view=week", r["Location"])
        self.assertIn(f"branch={self.cc.pk}", r["Location"])
        self.assertEqual(RosterEntry.objects.filter(employee=self.a).count(), 7)
        self.assertFalse(RosterEntry.objects.filter(employee=self.b).exists())
        dates = sorted(RosterEntry.objects.values_list("date", flat=True))
        self.assertEqual((dates[0].isoformat(), dates[-1].isoformat()), ("2026-12-07", "2026-12-13"))

    def test_monthly_generate_still_whole_month(self):
        from .models import RosterEntry

        self.client.post(reverse("roster_generate"), {"month": "2026-02"})
        self.assertEqual(RosterEntry.objects.filter(employee=self.a).count(), 28)
        self.assertEqual(RosterEntry.objects.filter(employee=self.b).count(), 28)
