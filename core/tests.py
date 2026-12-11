import time

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core.security import IdleLogoutMiddleware, ip_allowed


NETWORK_MODE = ["127.0.0.0/8", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]


@override_settings(ALLOWED_NETWORKS=NETWORK_MODE)
class LanOnlyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")

    def test_private_addresses_allowed(self):
        for ip in ("127.0.0.1", "192.168.1.25", "10.0.0.7", "172.20.1.1", "::1", "::ffff:192.168.1.9"):
            self.assertTrue(ip_allowed(ip), ip)

    def test_public_addresses_refused(self):
        for ip in ("8.8.8.8", "39.32.10.5", "172.32.0.1", "", None, "junk"):
            self.assertFalse(ip_allowed(ip), ip)

    @override_settings(LAN_ONLY=True)
    def test_outside_request_gets_access_denied(self):
        r = self.client.get(reverse("login"), REMOTE_ADDR="39.32.10.5")
        self.assertEqual(r.status_code, 403)
        self.assertIn("office network only", r.content.decode())
        # a forged header must not help
        r = self.client.get(reverse("login"), REMOTE_ADDR="39.32.10.5", HTTP_X_FORWARDED_FOR="192.168.1.2")
        self.assertEqual(r.status_code, 403)

    @override_settings(LAN_ONLY=True)
    def test_office_request_works(self):
        self.assertEqual(self.client.get(reverse("login"), REMOTE_ADDR="192.168.1.25").status_code, 200)

    @override_settings(LAN_ONLY=True, ALLOWED_NETWORKS=["127.0.0.0/8", "::1/128"])
    def test_standalone_refuses_other_office_computers(self):
        self.assertEqual(self.client.get(reverse("login"), REMOTE_ADDR="192.168.1.25").status_code, 403)
        self.assertEqual(self.client.get(reverse("login"), REMOTE_ADDR="127.0.0.1").status_code, 200)

    @override_settings(LAN_ONLY=True, ALLOWED_NETWORKS=["192.168.1.0/24"])
    def test_custom_network_list(self):
        self.assertEqual(self.client.get(reverse("login"), REMOTE_ADDR="192.168.2.5").status_code, 403)


@override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCK_MINUTES=15)
class LoginLockTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        User.objects.create_user("clerk1", password="x-Strong-pass-1", role="clerk")

    def login(self, password):
        return self.client.post(reverse("login"), {"username": "clerk1", "password": password})

    def test_locks_after_wrong_passwords(self):
        for _ in range(3):
            self.assertContains(self.login("wrong"), "ghalat hai")
        r = self.login("x-Strong-pass-1")          # right password, but locked now
        self.assertContains(r, "minute ke liye band hai")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_success_clears_counter(self):
        self.login("wrong")
        self.login("wrong")
        self.assertEqual(self.login("x-Strong-pass-1").status_code, 302)
        self.client.logout()
        self.login("wrong")
        self.login("wrong")
        self.assertEqual(self.login("x-Strong-pass-1").status_code, 302)


@override_settings(IDLE_LOGOUT_MINUTES=30)
class IdleLogoutTests(TestCase):
    def test_idle_session_is_logged_out(self):
        from core.features import sync_feature_flags

        sync_feature_flags()
        su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        self.client.force_login(su)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        s = self.client.session
        s[IdleLogoutMiddleware.KEY] = int(time.time()) - 31 * 60
        s.save()
        r = self.client.get(reverse("dashboard"))
        self.assertRedirects(r, reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)


class DefaultModeTests(TestCase):
    def test_default_mode_is_standalone(self):
        from django.conf import settings

        self.assertTrue(settings.STANDALONE)
        self.assertEqual(settings.ALLOWED_NETWORKS, ["127.0.0.0/8", "::1/128"])
