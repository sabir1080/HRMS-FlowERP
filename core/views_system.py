"""Administration -> System: backup, restore, update, restart / stop (Super Admin only)."""
from django.conf import settings
from django.contrib import messages
import uuid

from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import audit, demo, system
from .permissions import action_required

BOOT_ID = uuid.uuid4().hex   # changes every time the server starts


def system_ping(request):
    """Used by the "restarting..." page to notice the new server process."""
    return JsonResponse({"boot": BOOT_ID})


@action_required("settings")
def system_page(request):
    status = system.read_status(clear=True)
    if status:
        (messages.success if status.get("ok") else messages.error)(request, status.get("message", ""))
        return redirect("system")
    return render(request, "core/system.html", {
        "page_title": "System: Backup aur Update",
        "version": system.app_version(),
        "backups": system.list_backups()[:30],
        "backup_dir": system.backup_dir(),
        "data_dir": system.data_dir(),
        "db_kb": system.db_size_kb(),
        "is_sqlite": system.is_sqlite(),
        "launcher": system.under_launcher(),
        "standalone": settings.STANDALONE,
        "windows": system.is_windows(),
        "autostart": system.autostart_enabled(),
        "demo_loaded": demo.is_loaded(),
        "demo_can_load": demo.can_load(),
        "demo_password": demo.DEMO_PASSWORD,
    })


def _restarting(request, title, text, stop=False, back="system"):
    if stop:
        system.schedule_stop()
    else:
        system.schedule_restart()
    return render(request, "core/system_restart.html", {"title": title, "text": text, "stop": stop,
                                                        "boot": BOOT_ID, "back": back, "page_title": title})


@require_POST
@action_required("settings")
def system_backup(request):
    try:
        f = system.create_backup()
    except Exception as exc:
        messages.error(request, f"Backup nahi ban saka: {exc}")
    else:
        audit.log("other", None, description=f"Backup banaya: {f.name}")
        messages.success(request, f"Backup ban gaya: {f.name}. Isay Download karke USB mein bhi rakh lein.")
    return redirect("system")


@action_required("settings")
def system_backup_download(request, name):
    f = system.backup_path(name)
    if f is None:
        raise Http404
    audit.log("export", None, description=f"Backup download: {name}")
    return FileResponse(open(f, "rb"), as_attachment=True, filename=name)


@require_POST
@action_required("settings")
def system_backup_delete(request, name):
    f = system.backup_path(name)
    if f is None:
        raise Http404
    if len(system.list_backups()) <= 1:
        messages.error(request, "Aakhri backup delete nahi ho sakta. Pehle naya backup banayein.")
        return redirect("system")
    f.unlink()
    audit.log("delete", None, description=f"Backup delete: {name}")
    messages.success(request, f"Backup {name} delete ho gaya.")
    return redirect("system")


def _need_launcher(request):
    if not system.under_launcher():
        messages.error(request, "Yeh kaam sirf HRMS ke Desktop icon se chalne wale server par hota hai.")
        return True
    return False


@require_POST
@action_required("settings")
def system_update(request):
    if _need_launcher(request):
        return redirect("system")
    up = request.FILES.get("update_file")
    if not up:
        messages.error(request, "Pehle update ki zip file chunein.")
        return redirect("system")
    ok, msg, version = system.stage_update(up)
    if not ok:
        messages.error(request, msg)
        return redirect("system")
    try:
        backup = system.create_backup()
    except Exception as exc:
        (system.pending_dir() / "update.zip").unlink(missing_ok=True)
        messages.error(request, f"Update se pehle backup nahi ban saka, is liye update roka gaya: {exc}")
        return redirect("system")
    audit.log("other", None, description=f"Update shuru: version {version} (backup {backup.name})")
    return _restarting(request, "Update lag raha hai",
                       f"Pehle backup ban gaya ({backup.name}). Ab naya version {version} lag raha hai. "
                       "Is mein aadha se ek minute lag sakta hai. Page khud wapas aa jayega.")


@require_POST
@action_required("settings")
def system_restore(request):
    if _need_launcher(request):
        return redirect("system")
    if not system.is_sqlite():
        messages.error(request, "Restore sirf is computer ke apne database (SQLite) par hota hai.")
        return redirect("system")
    if request.POST.get("confirm", "").strip().upper() != "RESTORE":
        messages.error(request, 'Pakka karne ke liye khane mein RESTORE likhein.')
        return redirect("system")
    up = request.FILES.get("backup_file")
    name = request.POST.get("backup_name", "")
    ok, msg = system.stage_restore(uploaded=up) if up else system.stage_restore(backup_name=name)
    if not ok:
        messages.error(request, msg)
        return redirect("system")
    try:
        safety = system.create_backup()
    except Exception as exc:
        (system.pending_dir() / "restore.zip").unlink(missing_ok=True)
        messages.error(request, f"Restore se pehle mojooda data ka backup nahi ban saka, is liye roka gaya: {exc}")
        return redirect("system")
    audit.log("other", None, description=f"Restore shuru (mojooda data ka backup: {safety.name})")
    return _restarting(request, "Backup wapas lag raha hai",
                       f"Mojooda data ka backup pehle ban gaya ({safety.name}). Ab chuna hua backup lag raha hai. "
                       "Iske baad dobara login karna hoga.")


@require_POST
@action_required("settings")
def system_restart(request):
    if _need_launcher(request):
        return redirect("system")
    audit.log("other", None, description="Server restart")
    return _restarting(request, "HRMS restart ho raha hai", "Kuch second mein page khud wapas aa jayega.")


@require_POST
@action_required("settings")
def system_stop(request):
    if _need_launcher(request):
        return redirect("system")
    audit.log("other", None, description="Server band kiya")
    return _restarting(request, "HRMS band ho gaya",
                       "Dobara kholne ke liye Desktop par HRMS ke icon par double-click karein.", stop=True)


@require_POST
@action_required("settings")
def system_autostart(request):
    if not system.is_windows():
        messages.error(request, "Yeh sahuliyat sirf Windows par hai.")
        return redirect("system")
    on = request.POST.get("on") == "1"
    try:
        system.set_autostart(on)
    except OSError as exc:
        messages.error(request, f"Setting nahi badli: {exc}")
    else:
        messages.success(request, "Ab HRMS Windows ke saath khud shuru hoga." if on
                         else "Ab HRMS Windows ke saath khud shuru nahi hoga.")
    return redirect("system")


@require_POST
@action_required("settings")
def system_demo(request):
    """Load or remove the test data. A backup is taken first either way."""
    action = request.POST.get("action")
    if action not in ("load", "remove"):
        return redirect("system")
    if action == "load" and not demo.can_load():
        messages.error(request, "Test data sirf khali system mein dala ja sakta hai. Abhi employees mojood hain.")
        return redirect("system")
    try:
        system.create_backup()
    except Exception as exc:
        messages.error(request, f"Pehle backup nahi ban saka, is liye kuch nahi badla: {exc}")
        return redirect("system")
    try:
        if action == "load":
            info = demo.load(request.user)
            audit.log("other", None, description=f"Test data dala gaya ({info['employees']} employees)")
            names = ", ".join(u for u, _ in info["logins"])
            messages.success(request, f"Test data dal gaya: {info['employees']} employees, roster, haazri, "
                                      f"chhuttiyan aur pichle mahine ka payroll. Test logins: {names} "
                                      f"(password: {info['password']}).")
        else:
            n = demo.remove()
            audit.log("other", None, description=f"Test data hataya gaya ({n} employees)")
            messages.success(request, f"Test data hata diya gaya ({n} employees aur un ke tamam records). "
                                      "Ab asli data darj kar sakte hain.")
    except Exception as exc:
        messages.error(request, f"Kaam poora nahi hua, kuch nahi badla: {exc or type(exc).__name__}")
    return redirect("system")
