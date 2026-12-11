"""Roster generation, daily duty plan and roll-call logic."""
from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q

from core.models import Shift
from employees.models import Employee, PostingStint

from .models import OFF, AttendanceRecord, EmployeeRotation, RosterEntry


def month_bounds(d: date):
    start = d.replace(day=1)
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1) - timedelta(days=1)
    return start, end


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def shift_by_code():
    out = {}
    for s in Shift.objects.filter(is_active=True):
        out[(s.code or s.name[:1]).upper()] = s
    return out


def posted_days(emp_ids, start, end):
    """{emp_id: set(dates)} — the days each employee was posted at Police-15, Calling Center within the range."""
    out = defaultdict(set)
    for s in PostingStint.objects.filter(employee_id__in=emp_ids, posting_date__lte=end).filter(
            Q(transfer_date__isnull=True) | Q(transfer_date__gte=start)):
        a = max(s.posting_date, start)
        b = min(s.transfer_date or end, end)
        for d in daterange(a, b):
            out[s.employee_id].add(d)
    return out


def leave_map(emp_ids, start, end):
    """{(emp_id, date): LeaveApplication} for approved leaves (empty if Leave module not installed)."""
    try:
        from leaves.models import LeaveApplication
    except ImportError:
        return {}
    out = {}
    for a in LeaveApplication.objects.filter(employee_id__in=emp_ids, status="approved", start_date__lte=end,
                                             end_date__gte=start).select_related("leave_type"):
        for d in daterange(max(a.start_date, start), min(a.end_date, end)):
            out[(a.employee_id, d)] = a
    return out


# ---------------------------------------------------------------- roster
@transaction.atomic
def generate_roster(start: date, end: date, overwrite=False, employees=None):
    """Fill roster entries from rotation patterns (or the employee's fixed shift). Returns (created, updated)."""
    emps = list((employees if employees is not None else Employee.objects.posted_between(start, end))
                .filter(service_status="active").select_related("shift"))
    ids = [e.pk for e in emps]
    posted = posted_days(ids, start, end)
    rotations = {r.employee_id: r for r in EmployeeRotation.objects.filter(employee_id__in=ids)
                 .select_related("pattern")}
    codes = shift_by_code()
    existing = {(r.employee_id, r.date): r for r in RosterEntry.objects.filter(employee_id__in=ids,
                                                                              date__range=(start, end))}
    new, changed = [], []
    for e in emps:
        rot = rotations.get(e.pk)
        if rot is None and e.shift_id is None:
            continue
        for d in sorted(posted.get(e.pk, ())):
            if rot:
                code = rot.code_on(d)
                shift, off = (None, True) if code == OFF else (codes.get(code), False)
            else:
                shift, off = e.shift, False
            cur = existing.get((e.pk, d))
            if cur is None:
                new.append(RosterEntry(employee=e, date=d, shift=shift, is_off=off))
            elif overwrite or not cur.manual:
                if cur.shift_id != (shift.pk if shift else None) or cur.is_off != off or cur.manual:
                    cur.shift, cur.is_off, cur.manual = shift, off, False
                    changed.append(cur)
    RosterEntry.objects.bulk_create(new)
    RosterEntry.objects.bulk_update(changed, ["shift", "is_off", "manual"])
    return len(new), len(changed)


def planned(emp, d, roster=None, rotation=None, codes=None):
    """(shift, is_off) planned for an employee on a day: roster > rotation > fixed shift."""
    if roster is not None:
        return roster.shift, roster.is_off
    if rotation is not None:
        code = rotation.code_on(d)
        return (None, True) if code == OFF else ((codes or shift_by_code()).get(code), False)
    return emp.shift, False


def day_plan(d: date, shift=None):
    """
    Everyone posted on day `d` with their planned duty, leave and marked attendance.
    If `shift` is given, only people planned for that shift (plus anyone already marked in it).
    """
    emps = list(Employee.objects.posted_on(d).filter(service_status="active")
                .select_related("rank", "shift").order_by("rank__order", "name"))
    ids = [e.pk for e in emps]
    roster = {r.employee_id: r for r in RosterEntry.objects.filter(date=d, employee_id__in=ids).select_related("shift")}
    rotations = {r.employee_id: r for r in EmployeeRotation.objects.filter(employee_id__in=ids).select_related("pattern")}
    leaves = leave_map(ids, d, d)
    marks = {a.employee_id: a for a in AttendanceRecord.objects.filter(date=d, employee_id__in=ids)}
    codes = shift_by_code()
    rows = []
    for e in emps:
        sh, off = planned(e, d, roster.get(e.pk), rotations.get(e.pk), codes)
        mark = marks.get(e.pk)
        if shift is not None:
            in_shift = (sh is not None and sh.pk == shift.pk and not off) or (mark and mark.shift_id == shift.pk)
            if not in_shift:
                continue
        rows.append({"emp": e, "shift": sh, "off": off, "leave": leaves.get((e.pk, d)), "mark": mark,
                     "from_roster": e.pk in roster})
    return rows


def strength_summary(d: date):
    """Per shift: planned on duty, on leave, available vs minimum, and marked attendance counts."""
    rows = day_plan(d)
    out = []
    for s in Shift.objects.filter(is_active=True):
        mine = [r for r in rows if r["shift"] and r["shift"].pk == s.pk and not r["off"]]
        leave = sum(1 for r in mine if r["leave"])
        available = len(mine) - leave
        counts = defaultdict(int)
        for r in mine:
            if r["mark"]:
                counts[r["mark"].status] += 1
        present = counts["P"] + counts["L"] + counts["D"]
        marked = sum(counts.values())
        out.append({"shift": s, "planned": len(mine), "leave": leave, "available": available,
                    "min": s.min_strength, "short": s.min_strength and available < s.min_strength,
                    "present": present, "absent": counts["A"], "late": counts["L"], "marked": marked,
                    "unmarked": max(len(mine) - marked, 0), "counts": dict(counts),
                    "present_short": bool(marked) and s.min_strength and present < s.min_strength})
    off = sum(1 for r in rows if r["off"])
    return out, {"posted": len(rows), "off": off, "leave": sum(1 for r in rows if r["leave"])}


@transaction.atomic
def save_roll_call(d: date, shift, data: dict, user):
    """data: {emp_id: (status, time_in, remarks)}"""
    saved = 0
    for emp_id, (status, time_in, remarks) in data.items():
        if not status:
            AttendanceRecord.objects.filter(employee_id=emp_id, date=d).delete()
            continue
        AttendanceRecord.objects.update_or_create(employee_id=emp_id, date=d, defaults={
            "shift": shift, "status": status, "time_in": time_in, "remarks": remarks[:200], "marked_by": user})
        saved += 1
    return saved
