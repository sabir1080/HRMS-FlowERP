"""Leave reports (registered into the shared report engine)."""
from calendar import month_abbr
from collections import defaultdict
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.urls import reverse
from django.utils import timezone

from employees.models import Employee
from reports.registry import Result, badge, link, report

from .models import LeaveApplication, LeaveEntry, LeaveType, LeaveYear

LEAVE = "Leave"


def fmt(d):
    return d.strftime("%d-%m-%Y") if d else ""


def n(x):
    x = x or 0
    return float(x) if x % 1 else int(x)


def emp_link(e):
    return link(e.name, reverse("employee_detail", args=[e.pk]))


def _year(f):
    return f.get("leave_year") or LeaveYear.current() or LeaveYear.objects.first()


def _approved():
    return LeaveApplication.objects.filter(status="approved").select_related("employee__rank", "leave_type")


@report("leave_register", "Leave Register", LEAVE, filters=["date_from", "date_to", "leave_type", "rank"],
        icon="list", order=10, module="leave",
        description="Kisi muddat mein li gayi tamam chhuttiyan, order no. ke saath.")
def leave_register(request, f):
    qs = _approved().filter(end_date__gte=f["date_from"], start_date__lte=f["date_to"])
    if f.get("leave_type"):
        qs = qs.filter(leave_type=f["leave_type"])
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    rows = [[i, a.employee.belt_no, a.employee.rank.name, emp_link(a.employee), a.leave_type.code, fmt(a.start_date),
             fmt(a.end_date), n(a.days), a.order_no, a.sanctioned_by, a.reason]
            for i, a in enumerate(qs.order_by("start_date"), 1)]
    total = sum(r[7] for r in rows)
    return Result(["#", "Belt No", "Rank", "Name", "Type", "From", "To", "Days", "Order No", "Sanctioned By",
                   "Reason"], rows, numeric_cols=(7,), subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}",
                  summary=[("Records", len(rows)), ("Kul din", n(total))])


@report("on_leave", "On Leave on a Date", LEAVE, filters=["on_date", "leave_type"], icon="calendar", order=20,
        module="leave", description="Kisi bhi tareekh ko kaun kaun chhutti par tha / hai, wapsi ki tareekh ke saath.")
def on_leave(request, f):
    d = f.get("on_date") or timezone.localdate()
    qs = _approved().filter(start_date__lte=d, end_date__gte=d)
    if f.get("leave_type"):
        qs = qs.filter(leave_type=f["leave_type"])
    rows = [[i, a.employee.belt_no, a.employee.rank.name, emp_link(a.employee), a.employee.shift or "",
             a.leave_type.code, fmt(a.start_date), fmt(a.end_date), n(a.days), a.employee.mobile]
            for i, a in enumerate(qs.select_related("employee__shift").order_by("end_date"), 1)]
    posted = Employee.objects.posted_on(d).count()
    return Result(["#", "Belt No", "Rank", "Name", "Shift", "Type", "From", "Wapsi (To)", "Days", "Contact 1"], rows,
                  subtitle=f"{fmt(d)}", numeric_cols=(8,),
                  summary=[("Chhutti par", len(rows)), ("Posted", posted), ("Duty par", posted - len(rows))])


@report("leave_balances", "Leave Balance Statement", LEAVE, filters=["rank", "shift"], icon="grid", order=30,
        module="leave", description="Tamam posted employees ka har leave type ka mojooda balance.")
def leave_balances(request, f):
    types = list(LeaveType.objects.filter(is_active=True))
    emps = Employee.objects.posted().select_related("rank").order_by("rank__order", "name")
    if f.get("rank"):
        emps = emps.filter(rank=f["rank"])
    if f.get("shift"):
        emps = emps.filter(shift=f["shift"])
    sums = {(r["employee"], r["leave_type"]): r["s"] for r in LeaveEntry.objects.filter(employee__in=emps)
            .values("employee", "leave_type").annotate(s=Sum("days"))}
    rows = [[i, e.belt_no, e.rank.name, emp_link(e)] +
            [n(sums.get((e.pk, t.pk))) if t.gender in ("", e.gender) else "—" for t in types]
            for i, e in enumerate(emps, 1)]
    return Result(["#", "Belt No", "Rank", "Name"] + [t.code for t in types], rows,
                  numeric_cols=tuple(range(4, 4 + len(types))), subtitle=f"As on {fmt(timezone.localdate())}")


@report("leave_card", "Employee Leave Card", LEAVE, filters=["employee", "leave_year"], icon="file", order=40,
        module="leave", description="Ek employee ke har leave type ka saal bhar ka hisaab: credit, chhutti, balance.")
def leave_card_report(request, f):
    emp, year = f.get("employee"), _year(f)
    if not emp or not year:
        return Result(["Note"], [["Upar se employee chunein."]])
    rows = []
    for t in LeaveType.objects.all():
        before = LeaveEntry.objects.filter(employee=emp, leave_type=t, date__lt=year.start_date).exclude(
            year=year).aggregate(s=Sum("days"))["s"] or Decimal(0)
        entries = LeaveEntry.objects.filter(employee=emp, leave_type=t, year=year).order_by("date", "id")
        if not entries and not before:
            continue
        running = before
        rows.append([t.code, "", "Opening (pichle saal se)", "", "", n(before)])
        for e in entries:
            running += e.days
            rows.append([t.code, fmt(e.date), e.get_kind_display(), e.remarks, n(e.days), n(running)])
    return Result(["Type", "Date", "Entry", "Detail", "Days (+/−)", "Balance"], rows, numeric_cols=(4, 5),
                  subtitle=f"{emp} · {year}")


@report("leave_monthly", "Monthly Leave Summary", LEAVE, filters=["leave_year"], icon="chart", order=50,
        module="leave", description="Har maheene har leave type ke kitne din aur kitni chhuttiyan.")
def leave_monthly(request, f):
    year = _year(f)
    types = list(LeaveType.objects.all())
    grid = defaultdict(lambda: defaultdict(Decimal))
    counts = defaultdict(int)
    if year:
        for a in _approved().filter(year=year):
            grid[a.start_date.month][a.leave_type_id] += a.days
            counts[a.start_date.month] += 1
    rows, totals = [], [Decimal(0)] * len(types)
    for m in range(1, 13):
        vals = [grid[m][t.pk] for t in types]
        totals = [a + b for a, b in zip(totals, vals)]
        rows.append([month_abbr[m], counts[m]] + [n(v) for v in vals] + [n(sum(vals))])
    return Result(["Month", "Chhuttiyan"] + [f"{t.code} din" for t in types] + ["Kul din"], rows,
                  numeric_cols=tuple(range(1, len(types) + 3)),
                  total_row=["Total", sum(counts.values())] + [n(t) for t in totals] + [n(sum(totals))],
                  subtitle=str(year or ""))


@report("leave_top", "Most Leave Taken", LEAVE, filters=["leave_year", "leave_type"], icon="users", order=60,
        module="leave", description="Saal mein sab se zyada chhutti lene wale employees.")
def leave_top(request, f):
    year = _year(f)
    qs = _approved().filter(year=year) if year else _approved().none()
    if f.get("leave_type"):
        qs = qs.filter(leave_type=f["leave_type"])
    agg = (qs.values("employee").annotate(d=Sum("days"), c=Count("id")).order_by("-d")[:50])
    emps = {e.pk: e for e in Employee.objects.select_related("rank").filter(pk__in=[a["employee"] for a in agg])}
    rows = [[i, emps[a["employee"]].belt_no, emps[a["employee"]].rank.name, emp_link(emps[a["employee"]]), a["c"],
             n(a["d"])] for i, a in enumerate(agg, 1)]
    return Result(["#", "Belt No", "Rank", "Name", "Kitni dafa", "Kul din"], rows, numeric_cols=(4, 5),
                  subtitle=str(year or ""))


@report("leave_certificates", "Missing Medical Certificates", LEAVE, filters=["leave_year"], icon="alert",
        order=70, module="leave", description="Jin chhuttiyon ke liye certificate zaroori tha magar upload nahi hua.")
def leave_certificates(request, f):
    year = _year(f)
    qs = _approved().filter(leave_type__requires_certificate=True, certificate="")
    if year:
        qs = qs.filter(year=year)
    rows = [[i, a.employee.belt_no, a.employee.rank.name, emp_link(a.employee), a.leave_type.code,
             fmt(a.start_date), fmt(a.end_date), n(a.days), link("Upload", reverse("leave_update", args=[a.pk]))]
            for i, a in enumerate(qs.order_by("start_date"), 1)]
    return Result(["#", "Belt No", "Rank", "Name", "Type", "From", "To", "Days", ""], rows, numeric_cols=(7,),
                  summary=[("Total", len(rows))])


@report("leave_negative", "Negative / Low Balance", LEAVE, filters=["leave_type"], icon="alert", order=80,
        module="leave", description="Jin ka balance manfi (ya zero) hai, taake hisaab theek kiya ja sake.")
def leave_negative(request, f):
    qs = LeaveEntry.objects.values("employee", "leave_type").annotate(s=Sum("days")).filter(s__lte=0)
    if f.get("leave_type"):
        qs = qs.filter(leave_type=f["leave_type"])
    types = {t.pk: t for t in LeaveType.objects.all()}
    emps = {e.pk: e for e in Employee.objects.select_related("rank").filter(pk__in=[r["employee"] for r in qs])}
    rows = []
    for r in sorted(qs, key=lambda r: r["s"]):
        e = emps[r["employee"]]
        rows.append([len(rows) + 1, e.belt_no, e.rank.name, emp_link(e), types[r["leave_type"]].code,
                     badge(n(r["s"]), "critical" if r["s"] < 0 else "warning")])
    return Result(["#", "Belt No", "Rank", "Name", "Type", "Balance"], rows, summary=[("Total", len(rows))])


@report("leave_closing", "Year-end Closing Report", LEAVE, filters=["leave_year"], icon="history", order=90,
        module="leave", description="Saal ke aakhir mein kitni chhutti lapse hui aur kitni agle saal gayi.")
def leave_closing(request, f):
    from .services import closing_preview

    year = _year(f)
    if not year:
        return Result(["Note"], [["Koi leave year nahi."]])
    lapse_map = {(e.employee_id, e.leave_type_id): -e.days for e in
                 LeaveEntry.objects.filter(year=year, kind="lapse")}
    rows = []
    for r in closing_preview(year):
        e, t = r["employee"], r["leave_type"]
        if year.is_open:
            lapse, carry, bal = r["lapse"], r["carry"], r["balance"]
        else:  # already closed: balance after lapse is what was carried
            lapse = lapse_map.get((e.pk, t.pk), Decimal(0))
            carry, bal = r["balance"], r["balance"] + lapse
        rows.append([len(rows) + 1, e.belt_no, e.rank.name, emp_link(e), t.code, n(bal), n(lapse), n(carry)])
    note = "Andaza (saal abhi open hai)" if year.is_open else f"Closed {fmt(year.closed_at)}"
    return Result(["#", "Belt No", "Rank", "Name", "Type", "Saal ke aakhir balance", "Lapse", "Carry forward"], rows,
                  numeric_cols=(5, 6, 7), subtitle=f"{year} · {note}",
                  summary=[("Kul lapse", n(sum(r[6] for r in rows))), ("Kul carry forward", n(sum(r[7] for r in rows)))])
