"""
Backup database + uploaded files into a single timestamped .zip.

    python manage.py backup               -> backups/police15-hrms-YYYYmmdd-HHMM.zip
    python manage.py backup --keep 30     -> keep only the newest 30 backups

Schedule it daily with Windows Task Scheduler (see README).
"""
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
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
                snap = Path(tmp) / "db.sqlite3"
                src = sqlite3.connect(str(db["NAME"]))
                dst = sqlite3.connect(str(snap))
                with dst:
                    src.backup(dst)
                src.close()
                dst.close()
                zf.write(snap, "db.sqlite3")
            # Always add a portable JSON dump as well
            dump = Path(tmp) / "data.json"
            with open(dump, "w", encoding="utf-8") as fh:
                call_command("dumpdata", "--natural-foreign", "--exclude=contenttypes", "--exclude=auth.permission",
                             "--exclude=sessions", "--indent=1", stdout=fh)
            zf.write(dump, "data.json")
            from django.core.files.storage import FileSystemStorage, default_storage

            if not isinstance(default_storage, FileSystemStorage):
                # Files kept in the database (MEDIA_STORAGE=db) are also written out as normal files.
                from core.models import StoredFile

                for sf in StoredFile.objects.iterator():
                    zf.writestr(f"media/{sf.name}", bytes(sf.content))
            media = Path(settings.MEDIA_ROOT)
            if isinstance(default_storage, FileSystemStorage) and media.exists():
                for f in media.rglob("*"):
                    if f.is_file():
                        zf.write(f, Path("media") / f.relative_to(media))

        backups = sorted(out_dir.glob("police15-hrms-*.zip"), reverse=True)
        for old in backups[opts["keep"]:]:
            old.unlink(missing_ok=True)

        size = target.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(f"Backup ready: {target} ({size:,.0f} KB)"))
