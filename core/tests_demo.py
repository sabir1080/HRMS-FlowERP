from django.test import TransactionTestCase
from django.urls import reverse

from accounts.models import User


class DemoDataTests(TransactionTestCase):
    def setUp(self):
        from core.features import sync_feature_flags

        sync_feature_flags()
        self.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        self.client.force_login(self.su)

    def test_load_check_and_remove(self):
        from attendance.models import AttendanceRecord, RosterEntry
        from core import demo
        from employees.models import Employee
        from leaves.models import LeaveApplication
        from payroll.models import Payslip

        r = self.client.post(reverse("system_demo"), {"action": "load"}, follow=True)
        self.assertContains(r, "Test data dal gaya")
        self.assertEqual(Employee.objects.count(), 37)
        self.assertTrue(RosterEntry.objects.exists())
        self.assertTrue(AttendanceRecord.objects.exists())
        self.assertGreater(LeaveApplication.objects.filter(status="approved").count(), 8)
        self.assertTrue(LeaveApplication.objects.filter(status="pending").exists())
        self.assertTrue(Payslip.objects.exists())
        self.assertTrue(self.client.login(username="demo_clerk", password=demo.DEMO_PASSWORD))
        self.client.force_login(self.su)
        # every main page still opens with the data in
        for name in ("dashboard", "employee_list", "leave_home", "leave_balances", "attendance_home",
                     "roster_month", "payroll_home", "report_index"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        # cannot load twice
        self.client.post(reverse("system_demo"), {"action": "load"})
        self.assertEqual(Employee.objects.count(), 37)

        real = Employee.objects.create(name="Asli Banda", cnic="42101-1234567-1",
                                       rank=Employee.objects.first().rank)
        r = self.client.post(reverse("system_demo"), {"action": "remove"}, follow=True)
        self.assertContains(r, "Test data hata diya gaya")
        self.assertEqual(list(Employee.objects.all()), [real])
        self.assertFalse(User.objects.filter(username__startswith="demo_").exists())
        self.assertFalse(Payslip.objects.exists())
