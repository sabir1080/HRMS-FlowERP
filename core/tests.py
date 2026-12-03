from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from core.models import Rank
from employees.models import Employee


class SeedDemoTests(TestCase):
    def test_seed_and_clear_keep_real_data(self):
        from core.features import sync_feature_flags

        sync_feature_flags()
        real = Employee.objects.create(name="Real Person", cnic="42101-7777777-7", rank=Rank.objects.first())
        call_command("seed_demo", "--with-users", stdout=StringIO())
        demo = Employee.objects.filter(cnic__startswith="99999-")
        self.assertEqual(demo.count(), 24)
        self.assertTrue(demo.filter(branch__isnull=False, designation__isnull=False).exists())
        self.assertTrue(demo.first().pay)
        self.assertTrue(Employee.objects.filter(leaves__isnull=False, cnic__startswith="99999-").exists())
        self.assertTrue(Employee.objects.filter(attendance__isnull=False, cnic__startswith="99999-").exists())
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 4)

        call_command("seed_demo", "--clear", stdout=StringIO())
        self.assertFalse(Employee.objects.filter(cnic__startswith="99999-").exists())
        self.assertFalse(User.objects.filter(username__startswith="demo_").exists())
        self.assertTrue(Employee.objects.filter(pk=real.pk).exists())
