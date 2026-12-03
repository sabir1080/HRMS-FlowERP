from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import ProtectedError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.static import serve
from django.conf import settings

from . import audit
from .features import feature_required, request_features
from .forms import RankForm, ShiftForm, SiteSettingForm, UnitForm
from .models import AuditLog, FeatureFlag, Rank, Shift, SiteSetting, Unit
from django.core.exceptions import PermissionDenied

from .permissions import action_required, can
from .registry import DASHBOARD_PROVIDERS, FEATURES, PROFILE_TABS


# ------------------------------------------------------------------ Self-service portal
@action_required("self")
def my_portal(request):
    emp = request.user.employee
    enabled = request_features(request)
    tabs = []
    for tab in PROFILE_TABS:
        if tab.key in enabled:
            ctx = tab.func(request, emp) or {}
            tabs.append({"id": tab.tab_id, "label": tab.label, "icon": tab.icon, "template": tab.template,
                         "ctx": ctx, "count": ctx.get("count")})
    return render(request, "core/my_portal.html", {"emp": emp, "module_tabs": tabs, "page_title": "My Portal"})


# ------------------------------------------------------------------ Dashboard
@login_required
def dashboard(request):
    if not can(request.user, "view"):
        if can(request.user, "self"):
            return redirect("my_portal")
        raise PermissionDenied
    enabled = request_features(request)
    kpis, panels = [], []
    for provider in DASHBOARD_PROVIDERS:
        if provider.key != "core" and provider.key not in enabled:
            continue
        data = provider.func(request) or {}
        kpis.extend(data.get("kpis", []))
        panels.extend(data.get("panels", []))
    panels.sort(key=lambda p: p.get("order", 100))
    return render(request, "core/dashboard.html", {
        "kpis": kpis, "panels": panels, "page_title": "Dashboard", "today": timezone.localdate(),
    })


# ------------------------------------------------------------------ Feature control
@action_required("settings")
def feature_control(request):
    if request.method == "POST":
        flag = get_object_or_404(FeatureFlag, key=request.POST.get("key"))
        feature = FEATURES.get(flag.key)
        if flag.group == "system" or (feature and feature.planned):
            messages.error(request, f"'{flag.name}' ko abhi on/off nahi kiya ja sakta.")
        else:
            flag.enabled = request.POST.get("enabled") == "1"
            flag.updated_by = request.user
            flag.save()
            audit.log("toggle", flag, {"Enabled": [str(not flag.enabled), str(flag.enabled)]},
                      description=f"{flag.name} {'ON' if flag.enabled else 'OFF'}")
            messages.success(request, f"'{flag.name}' {'ON' if flag.enabled else 'OFF'} kar diya gaya.")
        return redirect(f"{request.path}#{flag.group}")

    groups = [
        ("module", "Modules", "Poore modules. Band karne par menu, dashboard aur reports se hat jayenge."),
        ("feature", "Features", "Modules ke andar ki sahuliyaat."),
        ("report", "Reports", "Har report ko alag se on/off karein."),
    ]
    flags = list(FeatureFlag.objects.exclude(group="system"))
    data = []
    for key, title, desc in groups:
        items = []
        for f in flags:
            if f.group != key:
                continue
            reg = FEATURES.get(f.key)
            items.append({"flag": f, "planned": bool(reg and reg.planned), "orphan": reg is None})
        data.append({"key": key, "title": title, "description": desc, "items": items,
                     "on": sum(1 for i in items if i["flag"].enabled)})
    return render(request, "core/features.html", {"groups": data, "page_title": "Feature Control"})


# ------------------------------------------------------------------ Master data
MASTERS = {
    "ranks": {"model": Rank, "form": RankForm, "title": "Ranks", "icon": "badge",
              "columns": [("name", "Rank"), ("short_name", "Short"), ("bps", "BPS"),
                          ("sanctioned_strength", "Sanctioned"), ("order", "Order"), ("is_active", "Active")],
              "help": "Ranks aur un ki sanctioned (manzoor shuda) asamiyan. Order se seniority tay hoti hai."},
    "shifts": {"model": Shift, "form": ShiftForm, "title": "Shifts", "icon": "clock",
               "columns": [("name", "Shift"), ("code", "Code"), ("timing", "Timing"), ("min_strength", "Min. nafri"),
                           ("order", "Order"), ("is_active", "Active")],
               "help": "Morning, Evening, Night, General. Waqt aur rang badal sakte hain."},
    "units": {"model": Unit, "form": UnitForm, "title": "Units / Stations", "icon": "building",
              "columns": [("name", "Unit / Station"), ("district", "District"), ("is_active", "Active")],
              "help": "Woh units jahan se employee aaya ya jahan transfer hua."},
}


@action_required("settings")
def master_list(request, kind="ranks"):
    if kind not in MASTERS:
        raise Http404
    cfg = MASTERS[kind]
    model = cfg["model"]
    edit_obj = None
    if request.GET.get("edit"):
        edit_obj = get_object_or_404(model, pk=request.GET["edit"])

    if request.method == "POST" and request.POST.get("delete"):
        obj = get_object_or_404(model, pk=request.POST["delete"])
        try:
            obj.delete()
            messages.success(request, f"'{obj}' delete ho gaya.")
        except ProtectedError:
            messages.error(request, f"'{obj}' istemal mein hai, delete nahi ho sakta. Is ko Inactive kar dein.")
        return redirect("master_list_kind", kind=kind)

    form = cfg["form"](request.POST or None, instance=edit_obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, f"'{obj}' save ho gaya.")
        return redirect("master_list_kind", kind=kind)

    rows = []
    for obj in model.objects.all():
        rows.append({"obj": obj, "cells": [getattr(obj, f) for f, _ in cfg["columns"]]})
    return render(request, "core/masters.html", {
        "kind": kind, "cfg": cfg, "masters": MASTERS, "form": form, "edit_obj": edit_obj, "rows": rows,
        "page_title": "Master Data",
    })


@action_required("settings")
def site_settings(request):
    obj = SiteSetting.get()
    obj = SiteSetting.objects.get(pk=obj.pk)
    form = SiteSettingForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Organisation settings save ho gayin.")
        return redirect("site_settings")
    return render(request, "core/site_settings.html", {"form": form, "page_title": "Organisation Settings"})


# ------------------------------------------------------------------ Audit log
@action_required("audit")
@feature_required("audit_log")
def audit_log(request):
    qs = AuditLog.objects.select_related("user")
    action = request.GET.get("action")
    if action:
        qs = qs.filter(action=action)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(object_repr__icontains=q) | qs.filter(model_label__icontains=q) | \
            qs.filter(user__username__icontains=q) | qs.filter(description__icontains=q)
    d_from, d_to = parse_date(request.GET.get("from", "") or ""), parse_date(request.GET.get("to", "") or "")
    if d_from:
        qs = qs.filter(timestamp__date__gte=d_from)
    if d_to:
        qs = qs.filter(timestamp__date__lte=d_to)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "core/audit_log.html", {
        "page_obj": page, "actions": AuditLog.ACTIONS, "page_title": "Audit Log",
        "querystring": params.urlencode(),
    })


# ------------------------------------------------------------------ Media & errors
@login_required
def protected_media(request, path):
    if not can(request.user, "view"):
        # Self-service users may only open their own photo and leave documents.
        emp = getattr(request.user, "employee", None)
        allowed = set()
        if emp is not None:
            if emp.photo:
                allowed.add(emp.photo.name)
            if hasattr(emp, "leaves"):
                allowed.update(n for n in emp.leaves.exclude(certificate="").values_list("certificate", flat=True))
        if path not in allowed:
            raise PermissionDenied
    from django.core.files.storage import FileSystemStorage, default_storage

    if isinstance(default_storage, FileSystemStorage):
        return serve(request, path, document_root=settings.MEDIA_ROOT)
    try:
        f = default_storage.open(path)
    except FileNotFoundError:
        raise Http404
    import mimetypes

    # The type comes from the file name, never from what the uploader claimed.
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    resp = HttpResponse(f.read(), content_type=ctype)
    if not (ctype.startswith("image/") and ctype != "image/svg+xml") and ctype != "application/pdf":
        resp["Content-Disposition"] = f'attachment; filename="{path.rsplit("/", 1)[-1]}"'
    resp["Cache-Control"] = "private, max-age=3600"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def error_403(request, exception=None):
    return render(request, "core/error.html", {
        "code": 403, "title": "Ijazat nahi hai",
        "message": "Aap ke role ko yeh safha dekhne ki ijazat nahi. Super Admin se rabta karein."}, status=403)


def error_404(request, exception=None):
    return render(request, "core/error.html", {
        "code": 404, "title": "Safha nahi mila",
        "message": "Jo safha aap dhoond rahe hain woh mojood nahi ya hata diya gaya hai."}, status=404)


# ------------------------------------------------------------------ Backup download
@action_required("settings")
def backup_download(request):
    """Super Admin: download a complete backup (data + photos/documents) as one zip."""
    if request.method == "POST":
        import tempfile
        from pathlib import Path

        from django.core.management import call_command
        from django.http import FileResponse

        tmp = tempfile.mkdtemp(prefix="hrms-backup-")
        from io import StringIO

        call_command("backup", dir=tmp, keep=1, stdout=StringIO())
        zip_path = next(Path(tmp).glob("police15-hrms-*.zip"))
        audit.log("export", None, description=f"Backup downloaded ({zip_path.stat().st_size // 1024} KB)")
        return FileResponse(open(zip_path, "rb"), as_attachment=True, filename=zip_path.name)
    return render(request, "core/backup.html", {"page_title": "Backup"})
