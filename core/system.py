"""System tasks that the Super Admin runs from the "System" page instead of .bat files:
backups, restore, code updates, restart / stop and "start with Windows".

Updates and restores cannot be applied while the server is serving requests, so they are
*staged* into data/pending/ and the server restarts itself; run_server.py applies them at start
(see run_server.apply_pending) before Django is loaded.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from functools import lru_cache
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import call_command

BACKUP_PREFIX = "police15-hrms-"
BACKUP_NAME_RE = re.compile(r"^police15-hrms-\d{8}-\d{6}\.zip$")

# Paths an update zip may never write to (data, settings, backups, the bundled Python).
PROTECTED_PREFIXES = ("data/", "backups/", "staticfiles/", ".venv/", ".git/", "python/", "updates_done/")
PROTECTED_FILES = (".env",)
REQUIRED_UPDATE_FILES = ("manage.py", "run_server.py", "config/settings.py")
MAX_UPDATE_BYTES = 100 * 1024 * 1024


# ------------------------------------------------------------------ paths & info
def base_dir() -> Path:
    return Path(settings.BASE_DIR)


def data_dir() -> Path:
    return base_dir() / "data"


def pending_dir() -> Path:
    d = data_dir() / "pending"
    d.mkdir(parents=True, exist_ok=True)
    return d


def backup_dir() -> Path:
    d = Path(os.environ.get("BACKUP_DIR") or base_dir() / "backups")
    d.mkdir(parents=True, exist_ok=True)
    return d


@lru_cache(maxsize=1)
def app_version() -> str:
    f = base_dir() / "version.txt"
    try:
        return f.read_text(encoding="utf-8").strip() or "dev"
    except OSError:
        return "dev"


def is_sqlite() -> bool:
    return settings.DATABASES["default"]["ENGINE"].endswith("sqlite3")


def under_launcher() -> bool:
    """True when started by run_server.py, which can restart itself and apply updates."""
    return os.environ.get("HRMS_LAUNCHER") == "1"


def is_windows() -> bool:
    return os.name == "nt"


STATUS_FILE = "system_status.json"


def read_status(clear=False):
    """Result of the last update / restore applied at start, shown once on the System page."""
    f = data_dir() / STATUS_FILE
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if clear:
        f.unlink(missing_ok=True)
    return data


# ------------------------------------------------------------------ backups
def create_backup() -> Path:
    out = StringIO()
    call_command("backup", dir=str(backup_dir()), stdout=out)
    return list_backups()[0]["path"]


def list_backups():
    items = []
    for f in sorted(backup_dir().glob(BACKUP_PREFIX + "*.zip"), reverse=True):
        if not BACKUP_NAME_RE.match(f.name):
            continue
        st = f.stat()
        items.append({"name": f.name, "path": f, "size_kb": st.st_size / 1024,
                      "when": datetime.fromtimestamp(st.st_mtime)})
    return items


def backup_path(name):
    """Resolve a backup file name safely (no paths, only our own backup files)."""
    if not BACKUP_NAME_RE.match(name or ""):
        return None
    f = backup_dir() / name
    return f if f.is_file() else None


def last_backup_time():
    items = list_backups()
    return items[0]["when"] if items else None


def backup_today_exists():
    last = last_backup_time()
    return bool(last and last.date() == datetime.now().date())


# ------------------------------------------------------------------ zip checks
def _safe_member(name):
    if not name or name.startswith(("/", "\\")) or ":" in name.split("/")[0]:
        return False
    parts = name.replace("\\", "/").split("/")
    return ".." not in parts


def _save_upload(uploaded, target: Path):
    with open(target, "wb") as fh:
        for chunk in uploaded.chunks():
            fh.write(chunk)


def check_update_zip(path: Path):
    """Return (ok, message, version)."""
    if path.stat().st_size > MAX_UPDATE_BYTES:
        return False, "File bohat bari hai. Yeh HRMS ki update file nahi lagti.", None
    try:
        with zipfile.ZipFile(path) as zf:
            names = [n.replace("\\", "/") for n in zf.namelist()]
            if not all(_safe_member(n) for n in names):
                return False, "Is zip mein ghalat raaste (paths) hain. Isay istemal na karein.", None
            missing = [r for r in REQUIRED_UPDATE_FILES if r not in names]
            if missing:
                return False, "Yeh HRMS ki update file nahi hai (zaroori files mojood nahi).", None
            if any(n.startswith(PROTECTED_PREFIXES) or n in PROTECTED_FILES for n in names):
                return False, "Is zip mein data ya settings hain. Update file mein sirf code hona chahiye.", None
            version = zf.read("version.txt").decode("utf-8", "replace").strip() if "version.txt" in names else "?"
    except zipfile.BadZipFile:
        return False, "Yeh sahi zip file nahi hai.", None
    return True, "", version


def check_backup_zip(path: Path):
    """Return (ok, message)."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = [n.replace("\\", "/") for n in zf.namelist()]
            if "db.sqlite3" not in names:
                return False, "Yeh HRMS ka backup nahi hai (database mojood nahi)."
            if not all(_safe_member(n) for n in names):
                return False, "Is zip mein ghalat raaste (paths) hain."
            if any(not (n == "db.sqlite3" or n == "data.json" or n.startswith("media/")) for n in names):
                return False, "Is backup mein anjaan files hain."
            with zf.open("db.sqlite3") as fh:
                if fh.read(16) != b"SQLite format 3\x00":
                    return False, "Backup ka database kharab hai."
    except zipfile.BadZipFile:
        return False, "Yeh sahi zip file nahi hai."
    return True, ""


def stage_update(uploaded):
    """Save an uploaded update zip after checking it. Returns (ok, message, version)."""
    tmp = pending_dir() / "upload-update.tmp"
    _save_upload(uploaded, tmp)
    ok, msg, version = check_update_zip(tmp)
    if not ok:
        tmp.unlink(missing_ok=True)
        return False, msg, None
    tmp.replace(pending_dir() / "update.zip")
    return True, "", version


def stage_restore(uploaded=None, backup_name=None):
    """Stage a backup (uploaded file or one from the backups folder) to be restored at restart."""
    tmp = pending_dir() / "upload-restore.tmp"
    if uploaded is not None:
        _save_upload(uploaded, tmp)
    else:
        src = backup_path(backup_name)
        if src is None:
            return False, "Backup file nahi mili."
        shutil.copyfile(src, tmp)
    ok, msg = check_backup_zip(tmp)
    if not ok:
        tmp.unlink(missing_ok=True)
        return False, msg
    tmp.replace(pending_dir() / "restore.zip")
    return True, ""


def has_pending():
    p = data_dir() / "pending"
    return (p / "update.zip").exists() or (p / "restore.zip").exists()


# ------------------------------------------------------------------ restart / stop
def _relaunch():
    script = base_dir() / "run_server.py"
    args = [sys.executable, str(script), "--restart", "--no-browser"]
    kwargs = {"cwd": str(base_dir()), "close_fds": True,
              "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if is_windows():
        kwargs["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(args, **kwargs)


def schedule_restart(delay=1.5):
    """Start a fresh server process and end this one (after the current response is sent)."""
    def run():
        time.sleep(delay)
        _relaunch()
        os._exit(0)
    threading.Thread(target=run, daemon=True).start()


def schedule_stop(delay=1.5):
    def run():
        time.sleep(delay)
        os._exit(0)
    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------------ start with Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "HRMS"


def _pythonw():
    exe = Path(sys.executable)
    alt = exe.with_name("pythonw.exe")
    return alt if alt.exists() else exe


def autostart_enabled():
    if not is_windows():
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            cmd = f'"{_pythonw()}" "{base_dir() / "run_server.py"}" --no-browser'
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except OSError:
                pass


# ------------------------------------------------------------------ misc
def db_size_kb():
    if not is_sqlite():
        return None
    try:
        return Path(settings.DATABASES["default"]["NAME"]).stat().st_size / 1024
    except OSError:
        return None


def sqlite_ok():
    if not is_sqlite():
        return True
    try:
        con = sqlite3.connect(str(settings.DATABASES["default"]["NAME"]))
        ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        con.close()
        return ok
    except sqlite3.Error:
        return False


# ------------------------------------------------------------------ "Doosre Computers": addresses & firewall
FIREWALL_RULE = "HRMS - Doosre Computers"


def this_computer_ips():
    """This computer's office-network IPv4 addresses (what the other computers type in Chrome)."""
    import socket

    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    # The address Windows would use to reach the office network (nothing is actually sent).
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "0.")))


def server_port():
    return int(os.environ.get("PORT", "8000"))


def listening_on_network():
    """True when this server process listens on the office network (not only on 127.0.0.1)."""
    return os.environ.get("HRMS_HOST_BOUND", "") not in ("", "127.0.0.1", "localhost", "::1")


def firewall_command(ips, port):
    """The netsh commands (run elevated) that allow only these addresses on HRMS's port.
    ips are validated AllowedComputer values (addresses / CIDR ranges), never free text."""
    delete = f'netsh advfirewall firewall delete rule name="{FIREWALL_RULE}"'
    if not ips:
        return delete
    remote = ",".join(ips)
    add = (f'netsh advfirewall firewall add rule name="{FIREWALL_RULE}" dir=in action=allow protocol=TCP '
           f'localport={int(port)} remoteip={remote} profile=any')
    return f"{delete} & {add}"


def firewall_rule_exists():
    if not is_windows():
        return None
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                           capture_output=True, text=True, timeout=20)
        return r.returncode == 0 and FIREWALL_RULE in r.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def apply_firewall(ips, port):
    """Ask Windows for administrator permission (UAC "Yes/No" on THIS computer's screen) and set the rule.
    Returns (ok, message)."""
    if not is_windows():
        return False, "Firewall sirf Windows par lagta hai."
    cmd = firewall_command(ips, port).replace("'", "")
    ps = (f"$p = Start-Process -FilePath cmd.exe -ArgumentList '/c {cmd}' -Verb RunAs -WindowStyle Hidden "
          f"-Wait -PassThru; exit $p.ExitCode")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return False, "Is computer ki screen par Windows ne ijazat maangi thi, magar 3 minute tak jawab nahi aaya."
    except OSError as exc:
        return False, f"Firewall nahi badla: {exc}"
    if r.returncode != 0:
        return False, ("Windows ne ijazat nahi di (ya 'No' dabaya gaya). Yeh button production computer par "
                       "khud baith kar dabayein aur Windows ke sawal par 'Yes' chunein.")
    return True, "Windows Firewall update ho gaya."
