"""
Backup database + uploaded files into a single timestamped .zip.

    python manage.py backup               -> backups/police15-hrms-YYYYmmdd-HHMM.zip
    python manage.py backup --keep 30     -> keep only the newest 30 backups

HRMS also makes one automatically every day, and the Super Admin can make one from
Administration -> System.
"""
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = "Create a zip backup of the database and uploaded files."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default=os.environ.get("BACKUP_DIR", str(settings.BASE_DIR / "backups")))
        parser.add_argument("--keep", type=int, default=60, help="How many recent backups to keep.")

    def handle(self, *args, **opts):
        out_dir = Path(opts["dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
        target = out_dir / f"police15-hrms-{stamp}.zip"
        db = settings.DATABASES["default"]

        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            if db["ENGINE"].endswith("sqlite3"):
                # Online-safe copy of the live SQLite database
                # Use Django's own connection (works for the live file and the in-memory test database).
                snap = Path(tmp) / "db.sqlite3"
                if connection.in_atomic_block:
                    raise CommandError("Backup cannot run inside a database transaction.")
                connection.ensure_connection()
                dst = sqlite3.connect(str(snap))
                with dst:
                    connection.connection.backup(dst)
                dst.close()
                zf.write(snap, "db.sqlite3")
            # Always add a portable JSON dump as well
            dump = Path(tmp) / "data.json"
            with open(dump, "w", encoding="utf-8") as fh:
                call_command("dumpdata", "--natural-foreign", "--exclude=contenttypes", "--exclude=auth.permission",
                             "--exclude=sessions", "--indent=1", stdout=fh)
            zf.write(dump, "data.json")
            media = Path(settings.MEDIA_ROOT)
            if media.exists():
                for f in media.rglob("*"):
                    if f.is_file():
                        zf.write(f, Path("media") / f.relative_to(media))

        backups = sorted(out_dir.glob("police15-hrms-*.zip"), reverse=True)
        for old in backups[opts["keep"]:]:
            old.unlink(missing_ok=True)

        size = target.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"Backup ready: {target} ({size:,.0f} KB)"))
