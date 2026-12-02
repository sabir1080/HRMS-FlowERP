import zipfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import LoginAttempt, User
from core.models import StoredFile
from core.storage import DatabaseStorage

DB_STORAGES = {"default": {"BACKEND": "core.storage.DatabaseStorage"},
               "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


def png(size=(2000, 1500)):
    from PIL import Image

    out = BytesIO()
    Image.effect_noise(size, 80).convert("RGB").save(out, "PNG")
    return out.getvalue()


class StorageTests(TestCase):
    def test_save_open_delete_and_shrink(self):
        st = DatabaseStorage()
        big = png()
        name = st.save("employees/photos/a.png", SimpleUploadedFile("a.png", big))
        obj = StoredFile.objects.get(name=name)
        self.assertLess(obj.size, len(big))          # shrunk
        self.assertTrue(st.exists(name))
        self.assertEqual(st.open(name).read()[:4], b"\x89PNG")
        name2 = st.save("employees/photos/a.png", SimpleUploadedFile("a.png", b"x"))
        self.assertNotEqual(name, name2)             # no overwrite
        self.assertEqual(st.listdir("employees/photos")[1], sorted([name.split("/")[-1], name2.split("/")[-1]]))
        st.delete(name)
        self.assertFalse(st.exists(name))

    @override_settings(STORAGES=DB_STORAGES)
    def test_served_only_to_logged_in_and_html_is_download(self):
        st = DatabaseStorage()
        st.save("leaves/certificates/x.html", SimpleUploadedFile("x.html", b"<script>alert(1)</script>",
                                                                  content_type="text/html"))
        st.save("employees/photos/p.jpg", SimpleUploadedFile("p.jpg", b"\xff\xd8jpeg"))
        url = "/media/leaves/certificates/x.html"
        self.assertEqual(self.client.get(url).status_code, 302)
        u = User.objects.create_user("v", password="x-Strong-pass-1", role="viewer")
        self.client.force_login(u)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        r = self.client.get("/media/employees/photos/p.jpg")
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertFalse(r.has_header("Content-Disposition"))
        self.assertEqual(self.client.get("/media/nope.jpg").status_code, 404)


class LoginSecurityTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("ali", password="Right-pass-123", role="admin")

    def login(self, pw, **extra):
        return self.client.post(reverse("login"), {"username": "ali", "password": pw}, **extra)

    @override_settings(LOGIN_MAX_ATTEMPTS=3)
    def test_lockout_after_wrong_passwords(self):
        for _ in range(3):
            self.assertContains(self.login("wrong"), "ghalat")
        r = self.login("Right-pass-123")              # correct, but locked
        self.assertContains(r, "band hai")
        self.assertNotIn("_auth_user_id", self.client.session)
        LoginAttempt.objects.all().delete()
        self.assertEqual(self.login("Right-pass-123").status_code, 302)

    def test_success_clears_failures(self):
        self.login("wrong")
        self.login("Right-pass-123")
        self.assertFalse(LoginAttempt.objects.filter(username="ali").exists())

    @override_settings(ADMIN_ALLOWED_IPS=["10.1.0.0/16"], PROXY_COUNT=1)
    def test_admin_ip_restriction(self):
        r = self.login("Right-pass-123", HTTP_X_FORWARDED_FOR="10.1.2.3, 203.0.113.9")   # real IP is the last one
        self.assertContains(r, "daftar ke network")
        r = self.login("Right-pass-123", HTTP_X_FORWARDED_FOR="203.0.113.9, 10.1.2.3")
        self.assertEqual(r.status_code, 302)
        # a clerk is not restricted
        User.objects.create_user("clerk1", password="Right-pass-123", role="clerk")
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "clerk1", "password": "Right-pass-123"},
                             HTTP_X_FORWARDED_FOR="203.0.113.9")
        self.assertEqual(r.status_code, 302)

    def test_password_rules_and_change(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        for bad in ("short1", "onlyletterslong", "1234567890123"):
            with self.assertRaises(ValidationError):
                validate_password(bad)
        validate_password("Police15-Hrms")
        self.client.force_login(self.u)
        r = self.client.post(reverse("password_change"), {"old_password": "Right-pass-123",
                                                          "new_password1": "New-secret-2026",
                                                          "new_password2": "New-secret-2026"})
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password("New-secret-2026"))


class BackupTests(TestCase):
    @override_settings(STORAGES=DB_STORAGES)
    def test_download_includes_data_and_db_files(self):
        su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        DatabaseStorage().save("branding/logo.png", SimpleUploadedFile("logo.png", b"PNGDATA"))
        self.client.force_login(su)
        self.assertEqual(self.client.get(reverse("backup_download")).status_code, 200)
        r = self.client.post(reverse("backup_download"))
        self.assertEqual(r.status_code, 200)
        z = zipfile.ZipFile(BytesIO(b"".join(r.streaming_content)))
        self.assertIn("data.json", z.namelist())
        self.assertEqual(z.read("media/branding/logo.png"), b"PNGDATA")

    def test_viewer_cannot_download(self):
        u = User.objects.create_user("v", password="x-Strong-pass-1", role="viewer")
        self.client.force_login(u)
        self.assertEqual(self.client.post(reverse("backup_download")).status_code, 403)
