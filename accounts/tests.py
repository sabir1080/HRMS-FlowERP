from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import User


class UserDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from core.features import sync_feature_flags

        sync_feature_flags()
        cls.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")

    def setUp(self):
        self.client.force_login(self.su)

    def test_never_used_account_is_deleted(self):
        u = User.objects.create_user("newclerk", password="x-Strong-pass-1", role="clerk")
        r = self.client.post(reverse("user_delete", args=[u.pk]))
        self.assertRedirects(r, reverse("user_list"))
        self.assertFalse(User.objects.filter(pk=u.pk).exists())

    def test_used_account_is_kept_with_message(self):
        u = User.objects.create_user("oldclerk", password="x-Strong-pass-1", role="clerk")
        User.objects.filter(pk=u.pk).update(last_login=timezone.now())
        r = self.client.post(reverse("user_delete", args=[u.pk]), follow=True)
        u.refresh_from_db()
        self.assertTrue(u.is_active)                       # not deleted, not changed
        self.assertContains(r, "delete nahi ho sakta")
        self.assertContains(r, "login history")

    def test_cannot_delete_self(self):
        self.client.post(reverse("user_delete", args=[self.su.pk]))
        self.assertTrue(User.objects.get(pk=self.su.pk).is_active)

    def test_get_not_allowed(self):
        u = User.objects.create_user("x", password="x-Strong-pass-1", role="clerk")
        self.assertEqual(self.client.get(reverse("user_delete", args=[u.pk])).status_code, 405)


class ThemeAndFooterTests(TestCase):
    def test_pages_have_theme_toggle_and_print_footer(self):
        from core.features import sync_feature_flags

        sync_feature_flags()
        su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        html = self.client.get(reverse("login")).content.decode()
        self.assertIn("data-theme-toggle", html)
        self.assertIn("Police-15, Calling Center", html)     # organisation name, not Django's own "site"
        self.assertIn("Airport, Karachi", html)
        self.client.force_login(su)
        html = self.client.get(reverse("dashboard")).content.decode()
        self.assertIn("data-theme-toggle", html)
        self.assertIn('class="powered-by print-only"', html)
        self.assertIn("<b><i>HRMS-FlowERP</i></b> - powered by:", html)
