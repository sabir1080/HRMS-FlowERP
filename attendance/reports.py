"""Attendance & roster reports."""
from collections import Counter, defaultdict
from datetime import date

from django.urls import reverse
from django.utils import timezone

from core.models import Shift
from employees.models import Employee
from reports.registry import Result, badge, link, report

from . import services
from .models import AttendanceRecord

ATT = "Attendance"


def fmt(d):
    return d.strftime("%d-%m-%Y") if d else ""


def emp_link(e):
    return link(e.name, reverse("employee_detail", args=[e.pk]))


def _month(f):
    today = timezone.localdate()
    y = f.get("year") or today.year
    m = f.get("month") or today.month
    return services.month_bounds(date(int(y), int(m), 1))


@report("att_daily", "Daily Attendance Summary", ATT, filters=["on_date"], icon="clock", order=10,
        module="attendance", description="Kisi din har shift ki nafri: planned, chhutti, haazir, ghair-haazir, baqi.")
def att_daily(request, f):
    d = f.get("on_date") or timezone.localdate()
    summary, totals = services.strength_summary(d)
    rows = []
    for s in summary:
        status = badge("Kam nafri", "critical") if s["present_short"] or s["short"] else badge("Theek", "good")
        rows.append([s["shift"].name, s["planned"], s["leave"], s["available"], s["min"] or "—", s["present"],
                     s["late"], s["absent"], s["unmarked"], status])
    return Result(["Shift", "Planned", "Chhutti", "Available", "Min", "Haazir", "Late", "Ghair-haazir", "Baqi",
                   "Status"], rows, numeric_cols=(1, 2, 3, 4, 5, 6, 7, 8), subtitle=fmt(d),
                  summary=[("Posted", totals["posted"]), ("Rest/Off", totals["off"]), ("Chhutti", totals["leave"])])


@report("att_register", "Monthly Attendance Register", ATT, filters=["year", "month", "shift", "rank"],
        icon="grid", order=20, module="attendance",
        description="Mahine ka register: har employee ki har din ki haazri (P, L, A, LV, O, D) aur totals.")
def att_register(request, f):
    start, end = _month(f)
    emps = Employee.objects.posted_between(start, end).select_related("rank").order_by("rank__order", "name")
    if f.get("shift"):
        emps = emps.filter(shift=f["shift"])
    if f.get("rank"):
        emps = emps.filter(rank=f["rank"])
    emps = list(emps)
    days = list(services.daterange(start, end))
    marks = {(a.employee_id, a.date): a.status for a in AttendanceRecord.objects.filter(
        employee__in=emps, date__range=(start, end))}
    rows = []
    for i, e in enumerate(emps, 1):
        codes = [marks.get((e.pk, d), "") for d in days]
        c = Counter(codes)
        rows.append([i, emp_link(e), e.rank.short_name or e.rank.name] + codes +
                    [c["P"] + c["L"] + c["D"], c["A"], c["LV"], c["L"]])
    cols = ["#", "Name", "Rank"] + [str(d.day) for d in days] + ["Haazir", "Absent", "Leave", "Late"]
    n = len(cols)
    return Result(cols, rows, numeric_cols=tuple(range(n - 4, n)), subtitle=f"{start:%B %Y}",
                  note="P=Present, L=Late, A=Absent, LV=Leave, O=Off, D=Duty outside")


@report("att_absentees", "Absentee Report", ATT, filters=["date_from", "date_to", "shift"], icon="alert", order=30,
        module="attendance",
        description="Ghair-haazir rehne wale, kitni dafa, aur lagataar ghair-haazri (3+ din) ka alert.")
def att_absentees(request, f):
    qs = AttendanceRecord.objects.filter(status="A", date__range=(f["date_from"], f["date_to"])).select_related(
        "employee__rank")
    if f.get("shift"):
        qs = qs.filter(shift=f["shift"])
    by_emp = defaultdict(list)
    for a in qs.order_by("date"):
        by_emp[a.employee].append(a.date)
    rows = []
    for e, ds in sorted(by_emp.items(), key=lambda kv: -len(kv[1])):
        streak = best = 1
        for a, b in zip(ds, ds[1:]):
            streak = streak + 1 if (b - a).days == 1 else 1
            best = max(best, streak)
        rows.append([len(rows) + 1, e.belt_no, e.rank.name, emp_link(e), len(ds), fmt(ds[-1]),
                     badge(f"{best} din lagataar", "critical") if best >= 3 else best, e.mobile])
    return Result(["#", "Belt No", "Rank", "Name", "Absent din", "Aakhri", "Lagataar", "Contact 1"], rows,
                  numeric_cols=(4,), subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}",
                  summary=[("Employees", len(rows)), ("Kul absent din", sum(r[4] for r in rows))])


@report("att_late", "Late Comers", ATT, filters=["date_from", "date_to", "shift"], icon="hourglass", order=40,
        module="attendance", description="Der se aane walon ki list aur ginti.")
def att_late(request, f):
    qs = AttendanceRecord.objects.filter(status="L", date__range=(f["date_from"], f["date_to"])).select_related(
        "employee__rank", "shift")
    if f.get("shift"):
        qs = qs.filter(shift=f["shift"])
    rows = [[i, fmt(a.date), a.shift or "", a.employee.belt_no, a.employee.rank.name, emp_link(a.employee),
             a.time_in.strftime("%H:%M") if a.time_in else "", a.remarks]
            for i, a in enumerate(qs.order_by("date"), 1)]
    c = Counter(r[5]["text"] for r in rows)
    return Result(["#", "Date", "Shift", "Belt No", "Rank", "Name", "Time in", "Remarks"], rows,
                  subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}",
                  summary=[("Records", len(rows))] + [(k, v) for k, v in c.most_common(5)])


@report("att_percentage", "Attendance Percentage", ATT, filters=["date_from", "date_to", "rank"], icon="chart",
        order=50, module="attendance", description="Har employee ki haazri ka tanasub (leave aur off ko chhor kar).")
def att_percentage(request, f):
    qs = AttendanceRecord.objects.filter(date__range=(f["date_from"], f["date_to"])).select_related("employee__rank")
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    stats = defaultdict(Counter)
    for a in qs:
        stats[a.employee][a.status] += 1
    rows = []
    for e, c in stats.items():
        duty = c["P"] + c["L"] + c["D"] + c["A"]
        pct = round((c["P"] + c["L"] + c["D"]) * 100 / duty, 1) if duty else 0
        rows.append([e.belt_no, e.rank.name, emp_link(e), duty, c["P"] + c["L"] + c["D"], c["A"], c["LV"],
                     badge(f"{pct}%", "good" if pct >= 95 else "warning" if pct >= 85 else "critical")])
    rows.sort(key=lambda r: float(r[7]["text"].rstrip("%")))
    return Result(["Belt No", "Rank", "Name", "Duty din", "Haazir", "Absent", "Leave", "%"], rows,
                  numeric_cols=(3, 4, 5, 6), subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}")


@report("roster_shortage", "Shift Strength vs Minimum", "Attendance", filters=["year", "month"], icon="users",
        order=60, module="roster",
        description="Roster ke mutabiq har din har shift ki nafri, aur jin dino minimum se kam hai.")
def roster_shortage(request, f):
    start, end = _month(f)
    shifts = list(Shift.objects.filter(is_active=True))
    rows = []
    for d in services.daterange(start, end):
        plan = services.day_plan(d)
        counts = Counter(r["shift"].pk for r in plan if r["shift"] and not r["off"] and not r["leave"])
        cells, short = [], False
        for s in shifts:
            n = counts.get(s.pk, 0)
            if s.min_strength and n < s.min_strength:
                cells.append(badge(f"{n} / {s.min_strength}", "critical"))
                short = True
            else:
                cells.append(n)
        rows.append([fmt(d), d.strftime("%a")] + cells + [badge("Kami", "critical") if short else ""])
    return Result(["Date", "Day"] + [s.name for s in shifts] + [""], rows, subtitle=f"{start:%B %Y}",
                  summary=[("Kami wale din", sum(1 for r in rows if r[-1]))],
                  note="Ginti mein rest/off aur chhutti wale shamil nahi.")
