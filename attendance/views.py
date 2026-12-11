import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from core.forms import StyledFormMixin
from core.features import feature_required
from core.models import Branch, Rank, Shift
from core.permissions import action_required
from employees.models import Employee

from . import services
from .models import OFF, AttendanceRecord, EmployeeRotation, RosterEntry, RotationPattern


def _date(request, key="date"):
    return parse_date(request.GET.get(key) or request.POST.get(key) or "") or timezone.localdate()


def _month(request):
    raw = request.GET.get("month") or request.POST.get("month") or ""
    try:
        return datetime.strptime(raw, "%Y-%m").date()
    except ValueError:
        return timezone.localdate().replace(day=1)


def _roster_period(request):
    """Monthly or weekly roster period from GET/POST.

    Returns (mode, start, end, prev_start, next_start, period_value) where period_value is what the
    month / week input holds (YYYY-MM or the week's Monday as YYYY-MM-DD).
    """
    src = request.POST if request.method == "POST" else request.GET
    mode = "week" if src.get("view") == "week" else "month"
    if mode == "week":
        d = parse_date(src.get("week") or "") or timezone.localdate()
        start = d - timedelta(days=d.weekday())          # Monday
        end = start + timedelta(days=6)
        return mode, start, end, start - timedelta(days=7), start + timedelta(days=7), start.isoformat()
    start, end = services.month_bounds(_month(request))
    return mode, start, end, (start - timedelta(days=1)).replace(day=1), end + timedelta(days=1), f"{start:%Y-%m}"


def _roster_filters(src):
    """Branch / shift / rank filters shared by the roster page and roster generation."""
    return {k: src.get(k, "") for k in ("branch", "shift", "rank") if (src.get(k) or "").isdigit()}


def _roster_employees(start, end, filters):
    emps = Employee.objects.posted_between(start, end).filter(service_status="active")
    if filters.get("branch"):
        emps = emps.filter(branch_id=filters["branch"])
    if filters.get("shift"):
        emps = emps.filter(shift_id=filters["shift"])
    if filters.get("rank"):
        emps = emps.filter(rank_id=filters["rank"])
    return emps


def _roster_query(mode, period, filters):
    from urllib.parse import urlencode

    params = {"view": mode, "week" if mode == "week" else "month": period}
    params.update(filters)
    return urlencode(params)


# ================================================================== Attendance
@action_required("view")
@feature_required("attendance")
def attendance_home(request):
    d = _date(request)
    summary, totals = services.strength_summary(d)
    marked = AttendanceRecord.objects.filter(date=d).count()
    absentees = AttendanceRecord.objects.filter(date=d, status="A").select_related("employee__rank", "shift")
    return render(request, "attendance/home.html", {
        "d": d, "summary": summary, "totals": totals, "marked": marked, "absentees": absentees,
        "prev": d - timedelta(days=1), "next": d + timedelta(days=1), "today": timezone.localdate(),
        "page_title": "Attendance",
    })


@action_required("edit")
@feature_required("attendance")
def roll_call(request, shift_pk):
    shift = get_object_or_404(Shift, pk=shift_pk)
    d = _date(request)
    if d > timezone.localdate():
        messages.error(request, "Aane wali tareekh ki haazri nahi lagayi ja sakti.")
        return redirect(f"{request.path}?date={timezone.localdate():%Y-%m-%d}")
    rows = services.day_plan(d, shift)
    if request.method == "POST":
        data = {}
        for r in rows:
            e = r["emp"]
            status = request.POST.get(f"s_{e.pk}", "")
            if status and status not in AttendanceRecord.Status.values:
                continue
            t = request.POST.get(f"t_{e.pk}") or None
            try:
                t = datetime.strptime(t, "%H:%M").time() if t else None
            except ValueError:
                t = None
            data[e.pk] = (status, t, request.POST.get(f"r_{e.pk}", "").strip())
        n = services.save_roll_call(d, shift, data, request.user)
        messages.success(request, f"{shift.name} shift ki haazri save ho gayi ({n} records), {d:%d-%m-%Y}.")
        return redirect(f"{request.path}?date={d:%Y-%m-%d}")
    for r in rows:
        if r["mark"]:
            r["status"] = r["mark"].status
        elif r["leave"]:
            r["status"] = "LV"
        else:
            r["status"] = ""
    return render(request, "attendance/roll_call.html", {
        "shift": shift, "d": d, "rows": rows, "statuses": AttendanceRecord.Status.choices,
        "shifts": Shift.objects.filter(is_active=True), "page_title": f"Roll Call: {shift.name}",
    })


# ================================================================== Roster
@action_required("view")
@feature_required("roster")
def roster_month(request):
    mode, start, end, prev_p, next_p, period = _roster_period(request)
    days = list(services.daterange(start, end))
    filters = _roster_filters(request.GET)
    emps = list(_roster_employees(start, end, filters).select_related("rank", "shift", "branch").order_by(
        "shift__order", "rank__order", "name"))
    ids = [e.pk for e in emps]
    entries = {(r.employee_id, r.date): r for r in RosterEntry.objects.filter(
        employee_id__in=ids, date__range=(start, end)).select_related("shift")}
    rotations = {r.employee_id: r for r in EmployeeRotation.objects.filter(employee_id__in=ids).select_related("pattern")}
    leaves = services.leave_map(ids, start, end)
    posted = services.posted_days(ids, start, end)
    codes = services.shift_by_code()
    shifts = list(Shift.objects.filter(is_active=True))
    per_day = defaultdict(lambda: defaultdict(int))
    rows = []
    today = timezone.localdate()
    for e in emps:
        cells = []
        for d in days:
            if d not in posted.get(e.pk, ()):
                cells.append({"d": d, "code": "", "na": True})
                continue
            entry = entries.get((e.pk, d))
            sh, off = services.planned(e, d, entry, rotations.get(e.pk), codes)
            lv = leaves.get((e.pk, d))
            code = OFF if off else ((sh.code or sh.name[:1]) if sh else "")
            if not off and sh and not lv:
                per_day[d][sh.pk] += 1
            cells.append({"d": d, "code": code, "color": sh.color if sh and not off else "",
                          "name": "Rest" if off else (sh.name if sh else ""),
                          "leave": lv.leave_type.code if lv else "", "planned": entry is not None,
                          "manual": entry.manual if entry else False, "today": d == today,
                          "weekend": d.weekday() == 6})
        rows.append({"emp": e, "cells": cells, "rotation": rotations.get(e.pk)})
    strength = []
    for s in shifts:
        vals = [{"n": per_day[d][s.pk], "short": bool(s.min_strength) and per_day[d][s.pk] < s.min_strength}
                for d in days]
        strength.append({"shift": s, "vals": vals, "short_days": sum(1 for v in vals if v["short"])})
    unplanned = sum(1 for r in rows for c in r["cells"] if not c.get("na") and not c.get("planned"))
    prev_period = f"{prev_p:%Y-%m}" if mode == "month" else prev_p.isoformat()
    next_period = f"{next_p:%Y-%m}" if mode == "month" else next_p.isoformat()
    title = f"{start:%B %Y}" if mode == "month" else f"Week {start:%d %b} – {end:%d %b %Y}"
    branch = Branch.objects.filter(pk=filters["branch"]).first() if filters.get("branch") else None
    return render(request, "attendance/roster.html", {
        "mode": mode, "start": start, "end": end, "period": period, "days": days, "rows": rows,
        "strength": strength, "shifts": shifts, "ranks": Rank.objects.all(),
        "branches": Branch.objects.filter(is_active=True) | Branch.objects.filter(pk=filters.get("branch") or 0),
        "shift_f": filters.get("shift", ""), "rank_f": filters.get("rank", ""), "branch_f": filters.get("branch", ""),
        "branch": branch, "filters": filters, "period_title": title,
        "prev_q": _roster_query(mode, prev_period, filters), "next_q": _roster_query(mode, next_period, filters),
        "month_q": _roster_query("month", f"{start:%Y-%m}", filters),
        "week_q": _roster_query("week", (start if mode == "month" and start.month != timezone.localdate().month
                                         else timezone.localdate()).isoformat(), filters),
        "unplanned": unplanned, "page_title": f"Duty Roster: {title}",
    })


@action_required("edit")
@feature_required("roster")
@require_POST
def roster_generate(request):
    mode, start, end, _prev, _next, period = _roster_period(request)
    filters = _roster_filters(request.POST)
    overwrite = request.POST.get("overwrite") == "1"
    created, updated = services.generate_roster(start, end, overwrite=overwrite,
                                                employees=_roster_employees(start, end, filters))
    label = f"{start:%B %Y}" if mode == "month" else f"{start:%d %b} – {end:%d %b %Y} (hafta)"
    if filters.get("branch"):
        branch = Branch.objects.filter(pk=filters["branch"]).first()
        if branch:
            label += f", {branch.name}"
    if overwrite:
        messages.success(request, f"{label} ka roster dobara bana: {created} naye, {updated} badle.")
    else:
        messages.success(request, f"{label} ka roster ban gaya: {created} naye din, {updated} tabdeeliyan. "
                                  "Haath se badle gaye din mehfooz hain.")
    return redirect(f"{reverse('roster_month')}?{_roster_query(mode, period, filters)}")


@action_required("edit")
@feature_required("roster")
@require_POST
def roster_cell(request):
    """AJAX: set one employee's duty for one day. code = shift code, 'O' for off, '' to reset."""
    try:
        payload = json.loads(request.body)
        emp = Employee.objects.get(pk=payload["employee"])
        d = date.fromisoformat(payload["date"])
        code = (payload.get("code") or "").upper()
    except (ValueError, KeyError, Employee.DoesNotExist):
        return JsonResponse({"ok": False, "error": "Ghalat request"}, status=400)
    if not Employee.objects.filter(pk=emp.pk).posted_on(d).exists():
        return JsonResponse({"ok": False, "error": "Is din employee Police-15, Calling Center par posted nahi tha."}, status=400)
    if code == "":
        RosterEntry.objects.filter(employee=emp, date=d).delete()
        return JsonResponse({"ok": True, "code": "", "color": ""})
    codes = services.shift_by_code()
    if code != OFF and code not in codes:
        return JsonResponse({"ok": False, "error": "Ghalat shift code"}, status=400)
    sh = None if code == OFF else codes[code]
    RosterEntry.objects.update_or_create(employee=emp, date=d, defaults={
        "shift": sh, "is_off": code == OFF, "manual": True})
    return JsonResponse({"ok": True, "code": code, "color": sh.color if sh else ""})


# ================================================================== Rotation patterns
class PatternForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = RotationPattern
        fields = ["name", "sequence", "description", "is_active"]


@action_required("settings")
@feature_required("roster")
def patterns(request):
    edit = get_object_or_404(RotationPattern, pk=request.GET["edit"]) if request.GET.get("edit") else None
    if request.method == "POST" and request.POST.get("delete"):
        p = get_object_or_404(RotationPattern, pk=request.POST["delete"])
        n = p.assignments.count()
        if n:
            # Deleting would silently drop these employees' rotation.
            messages.error(request, f"'{p.name}' {n} employee(s) ko diya hua hai, is liye delete nahi hua. Pehle "
                                    "Rotation assign se un ka pattern badlein, ya Edit karke Inactive kar dein.")
        else:
            p.delete()
            messages.success(request, "Pattern hata diya gaya.")
        return redirect("roster_patterns")
    form = PatternForm(request.POST or None, instance=edit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Rotation pattern save ho gaya.")
        return redirect("roster_patterns")
    items = []
    codes = services.shift_by_code()
    for p in RotationPattern.objects.all():
        try:
            seq = p.codes
        except ValidationError:
            seq = []
        items.append({"p": p, "seq": [{"c": c, "color": codes[c].color if c in codes else ""} for c in seq],
                      "count": p.assignments.count()})
    return render(request, "attendance/patterns.html", {
        "items": items, "form": form, "edit": edit, "shifts": Shift.objects.filter(is_active=True),
        "page_title": "Rotation Patterns"})


@action_required("edit")
@feature_required("roster")
def rotation_assign(request):
    emps = list(Employee.objects.posted().filter(service_status="active").select_related("rank", "shift")
                .order_by("shift__order", "rank__order", "name"))
    patterns_qs = list(RotationPattern.objects.filter(is_active=True))
    current = {r.employee_id: r for r in EmployeeRotation.objects.select_related("pattern")}
    if request.method == "POST":
        changed = 0
        for e in emps:
            pid = request.POST.get(f"p_{e.pk}", "")
            anchor = parse_date(request.POST.get(f"a_{e.pk}", "") or "")
            cur = current.get(e.pk)
            if not pid:
                if cur:
                    cur.delete()
                    changed += 1
                continue
            anchor = anchor or (cur.anchor_date if cur else timezone.localdate().replace(day=1))
            if not cur or str(cur.pattern_id) != pid or cur.anchor_date != anchor:
                EmployeeRotation.objects.update_or_create(employee=e, defaults={"pattern_id": pid,
                                                                               "anchor_date": anchor})
                changed += 1
        messages.success(request, f"{changed} employees ki rotation update hui. Roster dobara generate karein.")
        return redirect("roster_assign")
    rows = [{"emp": e, "rot": current.get(e.pk)} for e in emps]
    return render(request, "attendance/assign.html", {"rows": rows, "patterns": patterns_qs,
                                                     "today": timezone.localdate(),
                                                     "page_title": "Rotation Assignment"})
