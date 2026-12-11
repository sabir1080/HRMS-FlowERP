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
from core.models import Rank, Shift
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
    start, end = services.month_bounds(_month(request))
    days = list(services.daterange(start, end))
    shift_f = request.GET.get("shift")
    rank_f = request.GET.get("rank")
    emps = Employee.objects.posted_between(start, end).filter(service_status="active").select_related(
        "rank", "shift").order_by("shift__order", "rank__order", "name")
    if shift_f:
        emps = emps.filter(shift_id=shift_f)
    if rank_f:
        emps = emps.filter(rank_id=rank_f)
    emps = list(emps)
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
                          "leave": lv.leave_type.code if lv else "", "planned": entry is not None,
                          "manual": entry.manual if entry else False, "today": d == today,
                          "weekend": d.weekday() == 6})
        rows.append({"emp": e, "cells": cells, "rotation": rotations.get(e.pk)})
    strength = []
    for s in shifts:
        vals = [{"n": per_day[d][s.pk], "short": bool(s.min_strength) and per_day[d][s.pk] < s.min_strength}
                for d in days]
        strength.append({"shift": s, "vals": vals, "short_days": sum(1 for v in vals if v["short"])})
    prev_m = (start - timedelta(days=1)).replace(day=1)
    next_m = end + timedelta(days=1)
    unplanned = sum(1 for r in rows for c in r["cells"] if not c.get("na") and not c.get("planned"))
    return render(request, "attendance/roster.html", {
        "start": start, "days": days, "rows": rows, "strength": strength, "shifts": shifts,
        "ranks": Rank.objects.all(), "shift_f": shift_f, "rank_f": rank_f, "prev_m": prev_m, "next_m": next_m,
        "unplanned": unplanned, "page_title": f"Duty Roster: {start:%B %Y}",
    })


@action_required("edit")
@feature_required("roster")
@require_POST
def roster_generate(request):
    start, end = services.month_bounds(_month(request))
    created, updated = services.generate_roster(start, end, overwrite=request.POST.get("overwrite") == "1")
    messages.success(request, f"{start:%B %Y} ka roster ban gaya: {created} naye din, {updated} tabdeeliyan. "
                              "Haath se badle gaye din mehfooz hain." if request.POST.get("overwrite") != "1" else
                     f"{start:%B %Y} ka roster dobara bana: {created} naye, {updated} badle.")
    return redirect(f"{reverse('roster_month')}?month={start:%Y-%m}")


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
        get_object_or_404(RotationPattern, pk=request.POST["delete"]).delete()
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
