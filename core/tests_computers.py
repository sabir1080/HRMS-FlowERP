from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core import system
from core.models import AllowedComputer, SiteSetting

STANDALONE = dict(LAN_ONLY=True, ALLOWED_NETWORKS=["127.0.0.0/8", "::1/128"])


@override_settings(**STANDALONE)
class RemoteAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        cls.viewer = User.objects.create_user("incharge", password="x-Strong-pass-1", role="viewer")

    def setUp(self):
        cache.clear()

    def set_remote(self, on):
        s = SiteSetting.objects.get_or_create(pk=1)[0]
        s.remote_access = on
        s.save()

    def get(self, ip, url="login"):
        return self.client.get(reverse(url), REMOTE_ADDR=ip)

    def test_listed_computer_only_when_switched_on(self):
        AllowedComputer.objects.create(name="Incharge", ip="192.168.1.35")
        self.assertEqual(self.get("192.168.1.35").status_code, 403)        # switch off
        self.set_remote(True)
        self.assertEqual(self.get("192.168.1.35").status_code, 200)        # listed
        self.assertEqual(self.get("192.168.1.36").status_code, 403)        # not listed
        self.assertEqual(self.get("8.8.8.8").status_code, 403)             # internet
        self.assertEqual(self.get("127.0.0.1").status_code, 200)           # this computer always

    def test_inactive_and_deleted_computers_lose_access_at_once(self):
        self.set_remote(True)
        c = AllowedComputer.objects.create(name="Incharge", ip="192.168.1.35")
        self.assertEqual(self.get("192.168.1.35").status_code, 200)
        c.is_active = False
        c.save()
        self.assertEqual(self.get("192.168.1.35").status_code, 403)
        c.is_active = True
        c.save()
        self.assertEqual(self.get("192.168.1.35").status_code, 200)
        c.delete()
        self.assertEqual(self.get("192.168.1.35").status_code, 403)

    def test_range(self):
        self.set_remote(True)
        AllowedComputer.objects.create(name="Shift room", ip="192.168.5.0/24")
        self.assertEqual(self.get("192.168.5.77").status_code, 200)
        self.assertEqual(self.get("192.168.6.1").status_code, 403)

    def test_remote_user_works_by_role(self):
        self.set_remote(True)
        AllowedComputer.objects.create(name="Incharge", ip="192.168.1.35")
        self.client.force_login(self.viewer)
        self.assertEqual(self.get("192.168.1.35", "employee_list").status_code, 200)   # viewer can look
        self.assertEqual(self.get("192.168.1.35", "employee_create").status_code, 403)  # but not add
        self.assertEqual(self.get("192.168.1.35", "computers").status_code, 403)        # nor manage access

    def test_form_validation(self):
        self.client.force_login(self.su)
        url = reverse("computers")
        for bad in ("abc", "8.8.8.8", "127.0.0.1", "10.0.0.0/8"):
            r = self.client.post(url, {"name": "X", "ip": bad, "is_active": "on"})
            self.assertEqual(r.status_code, 200, bad)
        self.assertFalse(AllowedComputer.objects.exists())
        r = self.client.post(url, {"name": "Incharge", "ip": " 192.168.1.35 ", "is_active": "on"})
        self.assertRedirects(r, url)
        self.assertEqual(AllowedComputer.objects.get().ip, "192.168.1.35")
        r = self.client.post(url, {"name": "Dup", "ip": "192.168.1.35", "is_active": "on"})
        self.assertEqual(r.status_code, 200)                                  # duplicate refused
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_toggle_and_delete(self):
        self.client.force_login(self.su)
        with mock.patch.dict("os.environ", {"HRMS_LAUNCHER": ""}):
            self.client.post(reverse("computers_toggle"), {"on": "1"})
        self.assertTrue(SiteSetting.objects.get(pk=1).remote_access)
        c = AllowedComputer.objects.create(name="Incharge", ip="192.168.1.35")
        self.client.post(reverse("computers_delete", args=[c.pk]))
        self.assertFalse(AllowedComputer.objects.exists())

    def test_toggle_restarts_under_launcher(self):
        self.client.force_login(self.su)
        with mock.patch.dict("os.environ", {"HRMS_LAUNCHER": "1", "HRMS_HOST_BOUND": "127.0.0.1"}), \
                mock.patch.object(system, "schedule_restart") as restart:
            r = self.client.post(reverse("computers_toggle"), {"on": "1"})
        restart.assert_called_once()
        self.assertContains(r, "restart")

    def test_firewall_command(self):
        cmd = system.firewall_command(["192.168.1.35", "192.168.5.0/24"], 8000)
        self.assertIn('delete rule name="HRMS - Doosre Computers"', cmd)
        self.assertIn("remoteip=192.168.1.35,192.168.5.0/24", cmd)
        self.assertIn("localport=8000", cmd)
        self.assertNotIn("add rule", system.firewall_command([], 8000))


class LocalHostCheckTests(TestCase):
    def test_host_names(self):
        import socket

        from core.security import local_host_ok

        for ok in ("127.0.0.1:8000", "localhost:8000", "192.168.1.20:8000", "10.1.2.3", "[::1]:8000",
                   socket.gethostname() + ":8000"):
            self.assertTrue(local_host_ok(ok), ok)
        for bad in ("evil.example", "evil.example:8000", "8.8.8.8:8000", "", None, "127.0.0.1.evil.example"):
            self.assertFalse(local_host_ok(bad), bad)

    @override_settings(LOCAL_HOST_CHECK=True, LAN_ONLY=True, ALLOWED_NETWORKS=["127.0.0.0/8"])
    def test_middleware_refuses_foreign_host_name(self):
        User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        self.assertEqual(self.client.get(reverse("login"), HTTP_HOST="evil.example").status_code, 400)
        self.assertEqual(self.client.get(reverse("login"), HTTP_HOST="127.0.0.1:8000").status_code, 200)
