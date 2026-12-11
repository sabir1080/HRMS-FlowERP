import io
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core import system


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


GOOD_UPDATE = {"manage.py": "x", "run_server.py": "x", "config/settings.py": "x", "version.txt": "2027.01.01.5"}


class FirstSetupTests(TestCase):
    def test_fresh_install_goes_to_setup_and_creates_super_admin(self):
        r = self.client.get(reverse("login"))
        self.assertRedirects(r, reverse("first_setup"))
        r = self.client.post(reverse("first_setup"), {"full_name": "Sabir", "username": "admin",
                                                     "password1": "Mazboot-Pass-77", "password2": "Mazboot-Pass-77"})
        self.assertRedirects(r, reverse("dashboard"))
        u = User.objects.get(username="admin")
        self.assertTrue(u.is_super_admin)
        # setup closes after the first Super Admin exists
        self.client.logout()
        self.assertRedirects(self.client.get(reverse("first_setup")), reverse("login"))
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

    def test_weak_or_mismatched_password_refused(self):
        r = self.client.post(reverse("first_setup"), {"username": "admin", "password1": "123", "password2": "123"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse("first_setup"), {"username": "admin", "password1": "Mazboot-Pass-77",
                                                     "password2": "Other-Pass-77"})
        self.assertContains(r, "ek jaise nahi")
        self.assertFalse(User.objects.exists())


class SystemTestBase(TransactionTestCase):
    """No wrapping transaction: a SQLite backup cannot be taken inside one (the live app never does)."""

    def setUp(self):
        from core.features import sync_feature_flags

        sync_feature_flags()
        self.su = User.objects.create_user("boss", password="x-Strong-pass-1", role="superadmin")
        self.admin = User.objects.create_user("adm", password="x-Strong-pass-1", role="admin")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.object(system, "data_dir", return_value=self.tmp / "data")
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.tmp / "data").mkdir()
        env = mock.patch.dict("os.environ", {"BACKUP_DIR": str(self.tmp / "backups")})
        env.start()
        self.addCleanup(env.stop)
        self.client.force_login(self.su)


class SystemPageTests(SystemTestBase):
    def test_only_super_admin(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("system")).status_code, 403)
        self.assertEqual(self.client.post(reverse("system_backup")).status_code, 403)

    def test_page_and_backup_download_delete(self):
        self.assertEqual(self.client.get(reverse("system")).status_code, 200)
        self.client.post(reverse("system_backup"))
        backups = system.list_backups()
        self.assertEqual(len(backups), 1)
        name = backups[0]["name"]
        r = self.client.get(reverse("system_backup_download", args=[name]))
        self.assertEqual(r.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content))) as zf:
            self.assertIn("data.json", zf.namelist())
        # the last backup cannot be deleted
        self.client.post(reverse("system_backup_delete", args=[name]))
        self.assertEqual(len(system.list_backups()), 1)
        # no path tricks
        self.assertEqual(self.client.get(reverse("system_backup_download", args=["..%2Fsecret.zip"])).status_code, 404)

    def test_update_needs_launcher(self):
        up = SimpleUploadedFile("HRMS-update.zip", make_zip(GOOD_UPDATE))
        with mock.patch.dict("os.environ", {"HRMS_LAUNCHER": ""}):
            self.client.post(reverse("system_update"), {"update_file": up})
        self.assertFalse(system.has_pending())


@mock.patch.dict("os.environ", {"HRMS_LAUNCHER": "1"})
class UpdateRestoreTests(SystemTestBase):
    def post_update(self, files):
        up = SimpleUploadedFile("HRMS-update.zip", make_zip(files))
        with mock.patch.object(system, "schedule_restart") as restart:
            r = self.client.post(reverse("system_update"), {"update_file": up})
        return r, restart

    def test_good_update_is_staged_after_backup_and_restarts(self):
        r, restart = self.post_update(GOOD_UPDATE)
        self.assertContains(r, "2027.01.01.5")
        restart.assert_called_once()
        self.assertTrue((self.tmp / "data" / "pending" / "update.zip").exists())
        self.assertEqual(len(system.list_backups()), 1)          # backup made first

    def test_bad_updates_refused(self):
        bad = [
            {"readme.txt": "x"},                                         # not HRMS
            dict(GOOD_UPDATE, **{"data/db.sqlite3": "x"}),               # carries data
            dict(GOOD_UPDATE, **{".env": "DEBUG=true"}),                 # carries settings
            dict(GOOD_UPDATE, **{"../evil.py": "x"}),                    # path escape
        ]
        for files in bad:
            r, restart = self.post_update(files)
            self.assertRedirects(r, reverse("system"))
            restart.assert_not_called()
            self.assertFalse(system.has_pending(), files)

    def test_restore_needs_typed_confirmation_and_valid_backup(self):
        self.client.post(reverse("system_backup"))
        name = system.list_backups()[0]["name"]
        with mock.patch.object(system, "schedule_restart") as restart:
            self.client.post(reverse("system_restore"), {"backup_name": name, "confirm": "no"})
            restart.assert_not_called()
            up = SimpleUploadedFile("x.zip", make_zip({"db.sqlite3": "not a database"}))
            self.client.post(reverse("system_restore"), {"backup_file": up, "confirm": "RESTORE"})
            restart.assert_not_called()
            self.assertFalse(system.has_pending())
            self.client.post(reverse("system_restore"), {"backup_name": name, "confirm": "restore"})
            restart.assert_called_once()
        self.assertTrue((self.tmp / "data" / "pending" / "restore.zip").exists())


class ApplyPendingTests(TestCase):
    """run_server.apply_pending_update / apply_pending_restore on a temporary install folder."""

    def setUp(self):
        import run_server

        self.rs = run_server
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        p = mock.patch.object(run_server, "BASE_DIR", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        (self.tmp / "data" / "pending").mkdir(parents=True)
        (self.tmp / "data" / "keep.txt").write_text("real data")
        (self.tmp / ".env").write_text("SERVER_MODE=standalone")

    def test_update_replaces_code_but_never_data(self):
        files = dict(GOOD_UPDATE, **{"core/new.py": "print('new')"})
        (self.tmp / "data" / "pending" / "update.zip").write_bytes(make_zip(files))
        self.rs.apply_pending_update()
        self.assertEqual((self.tmp / "core" / "new.py").read_text(), "print('new')")
        self.assertEqual((self.tmp / "version.txt").read_text(), "2027.01.01.5")
        self.assertEqual((self.tmp / "data" / "keep.txt").read_text(), "real data")
        self.assertEqual((self.tmp / ".env").read_text(), "SERVER_MODE=standalone")
        self.assertFalse((self.tmp / "data" / "pending" / "update.zip").exists())
        self.assertIn('"ok": true', (self.tmp / "data" / "system_status.json").read_text())

    def test_restore_replaces_database_and_media(self):
        db = self.tmp / "data" / "db.sqlite3"
        con = sqlite3.connect(db)
        con.execute("create table t (v text)")
        con.execute("insert into t values ('current')")
        con.commit()
        con.close()
        snap = self.tmp / "snap.sqlite3"
        con = sqlite3.connect(snap)
        con.execute("create table t (v text)")
        con.execute("insert into t values ('from backup')")
        con.commit()
        con.close()
        (self.tmp / "data" / "pending" / "restore.zip").write_bytes(
            make_zip({"db.sqlite3": snap.read_bytes(), "media/photos/a.jpg": "img"}))
        media = self.tmp / "data" / "media"
        (media / "old").mkdir(parents=True)
        (media / "old" / "x.jpg").write_text("old")
        db_conf = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(db)}}
        with override_settings(DATABASES=db_conf, MEDIA_ROOT=str(media)):
            self.rs.apply_pending_restore()
        con = sqlite3.connect(db)
        self.assertEqual(con.execute("select v from t").fetchone()[0], "from backup")
        con.close()
        self.assertTrue((media / "photos" / "a.jpg").exists())
        self.assertFalse((media / "old" / "x.jpg").exists())
