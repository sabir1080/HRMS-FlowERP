"""
HRMS server (Windows friendly, no IIS/Apache needed).

The Windows installer starts this with pythonw.exe (no black window) from the desktop icon.
Everything else (backup, restore, update, restart, stop) is done from the app: Administration -> System.

Standalone (default, SERVER_MODE=standalone):
    Listens on 127.0.0.1 only, so the system opens on THIS computer only.
    The browser opens by itself. Starting it again while it runs just opens the browser.

Network (SERVER_MODE=network in .env):
    Other office computers open  http://<server-ip>:8000  in Chrome/Edge.

    python run_server.py
    python run_server.py --port 8001 --no-browser
"""
import argparse
import json
import os
import shutil
import socket
import sys
import threading
import time
import webbrowser
import zipfile
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# The bundled (embeddable) Python does not add the script folder to the path by itself.
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Paths an update may never touch; must match core.system.PROTECTED_*.
PROTECTED_PREFIXES = ("data/", "backups/", "staticfiles/", ".venv/", ".git/", "python/", "updates_done/")
PROTECTED_FILES = (".env",)


def _log_to_file_if_no_console():
    """pythonw.exe has no console; keep messages in data/logs/server.log instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    logs = BASE_DIR / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / "server.log"
    if log.exists() and log.stat().st_size > 5 * 1024 * 1024:
        log.replace(logs / "server.old.log")
    fh = open(log, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or fh
    sys.stderr = sys.stderr or fh


def lan_ips():
    from core.system import this_computer_ips

    return this_computer_ips()


def already_running(port):
    """True if something is already listening on this computer's port (e.g. HRMS started earlier)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_until_free(port, seconds=30):
    end = time.time() + seconds
    while time.time() < end and already_running(port):
        time.sleep(0.5)


def _write_status(kind, ok, message, **extra):
    f = BASE_DIR / "data" / "system_status.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = {"kind": kind, "ok": ok, "message": message, "when": datetime.now().strftime("%d-%m-%Y %H:%M")}
    data.update(extra)
    f.write_text(json.dumps(data), encoding="utf-8")


def _safe_member(name):
    if not name or name.startswith(("/", "\\")) or ":" in name.split("/")[0]:
        return False
    return ".." not in name.replace("\\", "/").split("/")


def apply_pending_update():
    """Unpack data/pending/update.zip over the program files. Never touches data, .env or backups.
    Runs before Django (and before any project module) is imported."""
    pending = BASE_DIR / "data" / "pending" / "update.zip"
    if not pending.exists():
        return
    try:
        with zipfile.ZipFile(pending) as zf:
            version = "?"
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if info.is_dir() or not _safe_member(name):
                    continue
                if name.startswith(PROTECTED_PREFIXES) or name in PROTECTED_FILES:
                    continue
                target = BASE_DIR / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if name == "version.txt":
                    version = target.read_text(encoding="utf-8").strip()
        done = BASE_DIR / "data" / "pending" / "done"
        done.mkdir(parents=True, exist_ok=True)
        pending.replace(done / f"update-{datetime.now():%Y%m%d-%H%M%S}.zip")
        _write_status("update", True, f"Update lag gaya. Naya version: {version}", version=version)
    except Exception as exc:  # keep starting with the files we have; the backup is safe
        pending.replace(pending.with_suffix(".failed"))
        _write_status("update", False, f"Update nahi lag saka: {exc}. Purana backup mehfooz hai.")


def apply_pending_restore():
    """Replace the database and uploaded files with data/pending/restore.zip (SQLite only)."""
    pending = BASE_DIR / "data" / "pending" / "restore.zip"
    if not pending.exists():
        return
    from django.conf import settings

    try:
        db = Path(settings.DATABASES["default"]["NAME"])
        media = Path(settings.MEDIA_ROOT)
        with zipfile.ZipFile(pending) as zf:
            names = zf.namelist()
            tmp_db = db.with_name(db.name + ".restoring")
            with zf.open("db.sqlite3") as src, open(tmp_db, "wb") as dst:
                shutil.copyfileobj(src, dst)
            for extra in (db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")):
                extra.unlink(missing_ok=True)
            tmp_db.replace(db)
            if any(n.startswith("media/") for n in names):
                if media.exists():
                    shutil.rmtree(media)
                for n in names:
                    if n.startswith("media/") and not n.endswith("/") and _safe_member(n):
                        target = media / n[len("media/"):]
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(n) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
        done = BASE_DIR / "data" / "pending" / "done"
        done.mkdir(parents=True, exist_ok=True)
        pending.replace(done / f"restore-{datetime.now():%Y%m%d-%H%M%S}.zip")
        _write_status("restore", True, "Backup wapas lag gaya (restore mukammal). Dobara login karein.")
    except Exception as exc:
        pending.replace(pending.with_suffix(".failed"))
        _write_status("restore", False, f"Restore nahi ho saka: {exc}. Purana data waise hi hai.")


def remote_access_on(settings):
    """True when the Super Admin switched on "Doosre Computers" (standalone mode only)."""
    if not settings.STANDALONE:
        return False
    try:
        from core.models import SiteSetting

        return bool(SiteSetting.get().remote_access)
    except Exception:
        return False


def daily_backup_loop():
    """One automatic backup a day while HRMS is running (checked every hour)."""
    from django.db import close_old_connections

    from core import system

    while True:
        try:
            if not system.backup_today_exists():
                system.create_backup()
        except Exception as exc:
            print(f" Automatic backup failed: {exc}")
        finally:
            close_old_connections()
        time.sleep(3600)


def main():
    _log_to_file_if_no_console()
    parser = argparse.ArgumentParser(description="Police-15, Calling Center HRMS server")
    parser.add_argument("--host", default=os.environ.get("HOST"))
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--restart", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    # 1. Program update first, before any project code is imported.
    apply_pending_update()

    import django
    from django.conf import settings
    from django.core.management import call_command

    # 2. Database restore, before Django opens the database.
    apply_pending_restore()
    django.setup()   # also reads .env
    port = args.port or int(os.environ.get("PORT", "8000"))
    local_url = f"http://127.0.0.1:{port}/"
    open_browser = not args.no_browser and not os.environ.get("RENDER_EXTERNAL_HOSTNAME")

    if args.restart:
        wait_until_free(port)
    elif already_running(port):
        print(f" HRMS pehle se chal raha hai. Browser khol raha hoon: {local_url}")
        if open_browser:
            webbrowser.open(local_url)
        return

    os.environ["HRMS_LAUNCHER"] = "1"   # lets the System page restart / update / stop the server
    os.environ["PORT"] = str(port)        # a restart (core.system._relaunch) keeps the same port
    if args.host:
        os.environ["HOST"] = args.host
    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)
    remote = remote_access_on(settings)
    host = args.host or ("0.0.0.0" if (not settings.STANDALONE or remote) else "127.0.0.1")
    os.environ["HRMS_HOST_BOUND"] = host  # lets "Doosre Computers" show whether a restart is still needed

    from waitress import serve

    from config.wsgi import application

    if settings.DATABASES["default"]["ENGINE"].endswith("sqlite3") and os.environ.get("AUTO_BACKUP", "1") != "0":
        threading.Thread(target=daily_backup_loop, daemon=True).start()

    print("=" * 64)
    print(f" Police-15, Calling Center, Airport, Karachi - HRMS ({datetime.now():%d-%m-%Y %H:%M})")
    print(f"   This computer : {local_url}")
    if settings.STANDALONE and not remote:
        print("   Standalone: sirf isi computer par chalta hai (network se band).")
    else:
        if remote:
            print("   Doosre Computers: sirf list wale computers khol sakte hain.")
        for ip in lan_ips():
            print(f"   Office network: http://{ip}:{port}/")
    print("=" * 64)
    sys.stdout.flush()
    if open_browser:
        threading.Timer(1.5, webbrowser.open, args=(local_url,)).start()
    serve(application, host=host, port=port, threads=args.threads, ident="Police15-HRMS")


if __name__ == "__main__":
    main()
