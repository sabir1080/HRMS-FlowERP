"""Employee, strength and posting/transfer reports."""
from calendar import month_name
from collections import Counter
from datetime import date, timedelta

from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from core.models import Rank, Shift, SiteSetting
from reports.registry import Result, badge, link, report

from .models import Employee, PostingStint, add_years, duration_text

STRENGTH, EMP, POST = "Strength / Nafri", "Employee", "Posting / Transfer"


def emp_link(e):
    return link(e.name, reverse("employee_detail", args=[e.pk]))


def fmt(d):
    return d.strftime("%d-%m-%Y") if d else ""


def _base(f):
    qs = Employee.objects.select_related("rank", "shift", "branch", "work_nature")
    if f.get("rank"):
        qs = qs.filter(rank=f["rank"])
    if f.get("branch"):
        qs = qs.filter(branch=f["branch"])
    if f.get("work_nature"):
        qs = qs.filter(work_nature=f["work_nature"])
    if f.get("shift"):
        qs = qs.filter(shift=f["shift"])
    return qs


def _status_badge(e):
    tone = {"active": "good", "suspended": "warning", "retired": "neutral", "deceased": "neutral",
            "dismissed": "critical", "resigned": "neutral"}.get(e.service_status, "neutral")
    return badge(e.get_service_status_display(), tone)


# ======================================================================= Strength
@report("strength_current", "Current Strength (Rank × Shift)", STRENGTH, icon="grid", order=10,
        description="Mojooda nafri: har rank ki har shift mein ginti, sanctioned aur khali asamiyan.")
def strength_current(request, f):
    shifts = list(Shift.objects.filter(is_active=True))
    posted = Employee.objects.posted()
    columns = ["Rank"] + [s.name for s in shifts] + ["Unassigned", "Total", "Sanctioned", "Vacant / (Excess)"]
    rows, totals = [], [0] * (len(shifts) + 4)
    for rank in Rank.objects.all():
        per = posted.filter(rank=rank)
        counts = [per.filter(shift=s).count() for s in shifts] + [per.filter(shift__isnull=True).count()]
        total = sum(counts)
        if not total and not rank.sanctioned_strength:
            continue
        vacant = rank.sanctioned_strength - total
        row_vals = counts + [total, rank.sanctioned_strength, vacant]
        rows.append([rank.name] + row_vals)
        totals = [a + b for a, b in zip(totals, row_vals)]
    n = len(columns)
    return Result(columns, rows, total_row=["Total"] + totals, numeric_cols=tuple(range(1, n)),
                  subtitle=f"As on {fmt(timezone.localdate())}")


@report("strength_on_date", "Strength on a Date", STRENGTH, filters=["on_date"], icon="calendar", order=20,
        description="Kisi bhi pichli tareekh ko Police-15, Calling Center par kitni nafri posted thi (rank-wise).")
def strength_on_date(request, f):
    on = f.get("on_date") or timezone.localdate()
    posted = Employee.objects.posted_on(on)
    rows = []
    for r in Rank.objects.annotate(n=Count("employees", filter=Q(employees__in=posted), distinct=True)).order_by(
            "order", "name"):
        if r.n:
            rows.append([r.name, r.n])
    total = sum(r[1] for r in rows)
    return Result(["Rank", "Posted"], rows, total_row=["Total", total], numeric_cols=(1,),
                  subtitle=f"Strength as on {fmt(on)}")


@report("directory", "Employee Directory (Phone List)", STRENGTH, filters=["rank", "branch", "shift"], icon="phone",
        order=30, description="Posted employees ke Contact 1, Contact 2 aur WhatsApp numbers.")
def directory(request, f):
    qs = _base(f).posted().order_by("rank__order", "name")
    rows = [[i, e.belt_no, e.rank.name, emp_link(e), e.branch or "", e.shift or "", e.mobile, e.alternate_mobile,
             e.whatsapp] for i, e in enumerate(qs, 1)]
    return Result(["#", "Belt No", "Rank", "Name", "Branch", "Shift", "Contact 1", "Contact 2", "WhatsApp"], rows,
                  summary=[("Total", len(rows))])


@report("shift_list", "Shift-wise Nominal Roll", STRENGTH, filters=["shift", "branch", "rank"], icon="clock", order=40,
        description="Har shift ki nafri ki list, rank-wise tarteeb mein.")
def shift_list(request, f):
    qs = _base(f).posted().with_posting().order_by("shift__order", "rank__order", "name")
    rows = [[i, e.shift.name if e.shift else "Unassigned", e.belt_no, e.rank.name, emp_link(e), e.branch or "",
             e.work_nature or "", fmt(e.current_posting_date), e.mobile] for i, e in enumerate(qs, 1)]
    by_shift = Counter(r[1] for r in rows)
    return Result(["#", "Shift", "Belt No", "Rank", "Name", "Branch", "Nature of Work", "Police-15 Joining Date",
                   "Contact 1"], rows,
                  summary=[(k, v) for k, v in by_shift.items()] + [("Total", len(rows))])


@report("branch_list", "Branch-wise Nominal Roll", STRENGTH, filters=["branch", "work_nature", "rank"],
        icon="layers", order=45, description="Har branch ki nafri, kaam (nature of work) aur shift ke saath.")
def branch_list(request, f):
    qs = _base(f).posted().with_posting().order_by("branch__order", "branch__name", "rank__order", "name")
    rows = [[i, e.branch.name if e.branch else "Unassigned", e.belt_no, e.rank.name, emp_link(e),
             e.work_nature or "", e.shift or "", fmt(e.current_posting_date), e.mobile] for i, e in enumerate(qs, 1)]
    by_branch = Counter(r[1] for r in rows)
    return Result(["#", "Branch", "Belt No", "Rank", "Name", "Nature of Work", "Shift", "Police-15 Joining Date",
                   "Contact 1"], rows,
                  summary=[(k, v) for k, v in by_branch.items()] + [("Total", len(rows))])


# ======================================================================= Employee
@report("retirement_due", "Retirement Due", EMP, filters=["months"], icon="hourglass", order=10,
        description="Jin ki retirement agle chand maheenon mein hai (ya umar poori ho chuki magar abhi posted hain).")
def retirement_due(request, f):
    site = SiteSetting.get()
    months = f.get("months") or site.retirement_alert_months
    today = timezone.localdate()
    horizon = today + timedelta(days=30 * months)
    dob_to = add_years(horizon, -site.retirement_age)
    qs = Employee.objects.posted().filter(date_of_birth__lte=dob_to).select_related("rank").order_by("date_of_birth")
    rows = []
    for i, e in enumerate(qs, 1):
        rd = e.retirement_date
        left = (rd - today).days
        status = badge("Overdue", "critical") if left < 0 else badge(f"{left} din", "warning" if left < 90 else "neutral")
        rows.append([i, e.belt_no, e.rank.name, emp_link(e), fmt(e.date_of_birth), fmt(rd), status, e.mobile])
    return Result(["#", "Belt No", "Rank", "Name", "Date of Birth", "Retirement Date", "Days Left", "Contact 1"],
                  rows, subtitle=f"Agle {months} maheene (retirement age {site.retirement_age})",
                  summary=[("Total", len(rows))])


@report("blood_group", "Blood Group List", EMP, filters=["blood_group", "shift"], icon="drop", order=20,
        description="Emergency ke liye blood group-wise list, mobile numbers ke saath.")
def blood_group(request, f):
    qs = _base(f).posted()
    if f.get("blood_group"):
        qs = qs.filter(blood_group=f["blood_group"])
    qs = qs.order_by("blood_group", "rank__order", "name")
    rows = [[i, e.blood_group or "—", e.belt_no, e.rank.name, emp_link(e), e.shift or "", e.mobile]
            for i, e in enumerate(qs, 1)]
    counts = Counter(r[1] for r in rows)
    return Result(["#", "Blood Group", "Belt No", "Rank", "Name", "Shift", "Contact 1"], rows,
                  summary=sorted(counts.items()))


@report("age_service", "Age & Service Length", EMP, filters=["rank"], icon="user", order=30,
        description="Posted employees ki umar aur kul service ki muddat.")
def age_service(request, f):
    qs = _base(f).posted().order_by("date_of_birth")
    rows = [[i, e.belt_no, e.rank.name, emp_link(e), fmt(e.date_of_birth), e.age if e.age is not None else "",
             fmt(e.date_of_joining), e.service_length, e.total_p15_text]
            for i, e in enumerate(qs, 1)]
    ages = [r[5] for r in rows if r[5] != ""]
    summary = [("Total", len(rows))]
    if ages:
        summary += [("Average age", round(sum(ages) / len(ages), 1)), ("Youngest", min(ages)), ("Oldest", max(ages))]
    return Result(["#", "Belt No", "Rank", "Name", "DOB", "Age", "Appointment", "Service", "Police-15, Calling Center Total"],
                  rows, summary=summary, numeric_cols=(5,))


@report("status_list", "Service Status List", EMP, filters=["service_status", "rank"], icon="badge", order=40,
        description="Suspended, retired, shaheed, dismissed waghaira employees ki list.")
def status_list(request, f):
    qs = _base(f).with_posting()
    if f.get("service_status"):
        qs = qs.filter(service_status=f["service_status"])
    else:
        qs = qs.exclude(service_status=Employee.ServiceStatus.ACTIVE)
    rows = [[i, e.belt_no, e.rank.name, emp_link(e), _status_badge(e),
             badge("Posted", "good") if e.is_posted else badge("Not posted"), e.mobile]
            for i, e in enumerate(qs.order_by("service_status", "rank__order", "name"), 1)]
    return Result(["#", "Belt No", "Rank", "Name", "Status", "Police-15, Calling Center", "Contact 1"], rows,
                  summary=[("Total", len(rows))])


@report("incomplete", "Incomplete Records", EMP, filters=["rank", "shift"], icon="alert", order=50,
        description="Jin ka record adhoora hai: photo, mobile, DOB, blood group waghaira missing.")
def incomplete(request, f):
    qs = _base(f).posted().order_by("rank__order", "name")
    rows = []
    missing_count = Counter()
    for e in qs:
        missing = e.missing_fields
        if missing:
            missing_count.update(missing)
            rows.append([len(rows) + 1, e.belt_no, e.rank.name, emp_link(e), ", ".join(missing), len(missing)])
    return Result(["#", "Belt No", "Rank", "Name", "Missing Fields", "Count"], rows, numeric_cols=(5,),
                  summary=missing_count.most_common())


@report("mobile_changes", "Mobile Number Changes", EMP, filters=["date_from", "date_to"], icon="phone",
        order=60, description="Kis employee ka mobile number kab badla.")
def mobile_changes(request, f):
    from .models import ContactHistory

    qs = ContactHistory.objects.select_related("employee__rank", "changed_by").filter(
        changed_at__date__gte=f["date_from"], changed_at__date__lte=f["date_to"])
    rows = [[i, timezone.localtime(c.changed_at).strftime("%d-%m-%Y %H:%M"), emp_link(c.employee),
             c.employee.rank.name, c.field_label, c.old_value, c.new_value, c.changed_by or ""]
            for i, c in enumerate(qs, 1)]
    return Result(["#", "Changed At", "Name", "Rank", "Field", "Old", "New", "Changed By"], rows,
                  subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}")


# ======================================================================= Posting / transfer
@report("arrivals", "Arrivals Register (Aamad)", POST, filters=["date_from", "date_to", "rank"], icon="arrow-in",
        order=10, description="Kisi muddat mein Police-15, Calling Center par kaun aaya, kahan se aur kis order se.")
def arrivals(request, f):
    qs = PostingStint.objects.select_related("employee__rank", "from_unit").filter(
        posting_date__gte=f["date_from"], posting_date__lte=f["date_to"])
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    rows = [[i, fmt(s.posting_date), s.employee.belt_no, s.employee.rank.name, emp_link(s.employee),
             s.from_unit or "", s.posting_order_no, fmt(s.posting_order_date),
             badge("Still posted", "good") if s.is_open else badge(f"Left {fmt(s.transfer_date)}")]
            for i, s in enumerate(qs.order_by("posting_date"), 1)]
    return Result(["#", "Posting Date", "Belt No", "Rank", "Name", "Came From", "Order No", "Order Date", "Status"],
                  rows, subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}", summary=[("Total arrivals", len(rows))])


@report("departures", "Departures Register (Rawangi)", POST, filters=["date_from", "date_to", "reason", "rank"],
        icon="arrow-out", order=20, description="Kaun Police-15, Calling Center se gaya, kahan, kis wajah se aur kitna arsa raha.")
def departures(request, f):
    qs = PostingStint.objects.select_related("employee__rank", "to_unit").filter(
        transfer_date__gte=f["date_from"], transfer_date__lte=f["date_to"])
    if f.get("reason"):
        qs = qs.filter(transfer_reason=f["reason"])
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    rows = [[i, fmt(s.transfer_date), s.employee.belt_no, s.employee.rank.name, emp_link(s.employee),
             s.to_unit or "", s.get_transfer_reason_display(), s.transfer_order_no, fmt(s.posting_date), s.duration]
            for i, s in enumerate(qs.order_by("transfer_date"), 1)]
    reasons = Counter(r[6] for r in rows)
    return Result(["#", "Transfer Date", "Belt No", "Rank", "Name", "Went To", "Reason", "Order No",
                   "Police-15 Joining Date", "Stay"], rows, subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}",
                  summary=list(reasons.items()) + [("Total departures", len(rows))])


@report("movement_summary", "Monthly Movement Summary", POST, filters=["year"], icon="chart", order=30,
        description="Har maheene: shuru ki nafri + aamad − rawangi = aakhir ki nafri.")
def movement_summary(request, f):
    year = int(f.get("year") or timezone.localdate().year)
    today = timezone.localdate()
    rows = []
    tot_in = tot_out = 0
    for m in range(1, 13):
        start = date(year, m, 1)
        if start > today:
            break
        end = (date(year + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        opening = Employee.objects.posted_on(start - timedelta(days=1)).count()
        arr = PostingStint.objects.filter(posting_date__gte=start, posting_date__lte=end).count()
        dep = PostingStint.objects.filter(transfer_date__gte=start, transfer_date__lte=end).count()
        closing = Employee.objects.posted_on(min(end, today)).count()
        tot_in += arr
        tot_out += dep
        rows.append([f"{month_name[m]} {year}", opening, arr, dep, closing, closing - opening])
    return Result(["Month", "Opening", "Arrivals", "Departures", "Closing", "Net change"], rows,
                  total_row=["Total", "", tot_in, tot_out, "", tot_in - tot_out], numeric_cols=(1, 2, 3, 4, 5),
                  subtitle=f"Year {year}")


@report("posting_register", "All Postings Register", POST, filters=["date_from", "date_to", "rank"], icon="list",
        order=40, description="Tamam postings (aamad se rawangi tak) jo is muddat mein kisi bhi waqt jari thin.")
def posting_register(request, f):
    qs = PostingStint.objects.select_related("employee__rank", "from_unit", "to_unit").filter(
        posting_date__lte=f["date_to"]).filter(Q(transfer_date__isnull=True) | Q(transfer_date__gte=f["date_from"]))
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    rows = [[i, emp_link(s.employee), s.employee.rank.name, fmt(s.posting_date), s.from_unit or "",
             fmt(s.transfer_date) or badge("Present", "good"), s.to_unit or "", s.get_transfer_reason_display(),
             s.duration]
            for i, s in enumerate(qs.order_by("employee__name", "posting_date"), 1)]
    return Result(["#", "Name", "Rank", "Posted On", "From", "Transferred On", "To", "Reason", "Stay"], rows,
                  subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}", summary=[("Total", len(rows))])


@report("long_posting", "Long Posting List", POST, filters=["years", "rank"], icon="hourglass", order=50,
        description="Jo mojooda posting mein muqarrara had (maslan 3 saal) se zyada arse se hain.")
def long_posting(request, f):
    years = f.get("years") or SiteSetting.get().long_posting_years
    cutoff = add_years(timezone.localdate(), -years)
    stints = PostingStint.objects.filter(transfer_date__isnull=True, posting_date__lte=cutoff).select_related(
        "employee__rank", "employee__shift")
    if f.get("rank"):
        stints = stints.filter(employee__rank=f["rank"])
    rows = [[i, s.employee.belt_no, s.employee.rank.name, emp_link(s.employee), s.employee.shift or "",
             fmt(s.posting_date), s.duration, s.employee.total_p15_text]
            for i, s in enumerate(stints.order_by("posting_date"), 1)]
    return Result(["#", "Belt No", "Rank", "Name", "Shift", "Police-15 Joining Date", "Current Stay", "Police-15, Calling Center Total"],
                  rows, subtitle=f"{years} saal se zyada", summary=[("Total", len(rows))])


@report("reposted", "Re-posted Employees", POST, filters=["min_count", "rank"], icon="repeat", order=60,
        description="Jo Police-15, Calling Center par 2 ya zyada dafa posted hue, tamam postings aur kul muddat ke saath.")
def reposted(request, f):
    min_count = f.get("min_count") or 2
    qs = _base(f).with_posting().filter(stint_count__gte=min_count).prefetch_related("stints").order_by(
        "-stint_count", "name")
    rows = []
    for i, e in enumerate(qs, 1):
        periods = "; ".join(f"{fmt(s.posting_date)}–{fmt(s.transfer_date) or 'present'}"
                            for s in sorted(e.stints.all(), key=lambda s: s.posting_date))
        rows.append([i, e.belt_no, e.rank.name, emp_link(e), e.stint_count, periods, e.total_p15_text,
                     badge("Posted", "good") if e.is_posted else badge("Not posted")])
    return Result(["#", "Belt No", "Rank", "Name", "Postings", "Periods", "Total Stay", "Now"], rows,
                  numeric_cols=(4,), summary=[("Total", len(rows))])


@report("unit_movement", "Unit-wise Movement", POST, filters=["date_from", "date_to"], icon="building", order=70,
        description="Kis unit se kitne log aaye aur kis unit ko kitne gaye.")
def unit_movement(request, f):
    came = Counter(str(s.from_unit or "Not specified") for s in PostingStint.objects.select_related("from_unit")
                   .filter(posting_date__gte=f["date_from"], posting_date__lte=f["date_to"]))
    went = Counter(str(s.to_unit or "Not specified") for s in PostingStint.objects.select_related("to_unit")
                   .filter(transfer_date__gte=f["date_from"], transfer_date__lte=f["date_to"]))
    units = sorted(set(came) | set(went), key=lambda u: -(came[u] + went[u]))
    rows = [[u, came[u], went[u], came[u] - went[u]] for u in units]
    return Result(["Unit", "Came From (In)", "Went To (Out)", "Net"], rows,
                  total_row=["Total", sum(came.values()), sum(went.values()), sum(came.values()) - sum(went.values())],
                  numeric_cols=(1, 2, 3), subtitle=f"{fmt(f['date_from'])} se {fmt(f['date_to'])}")


@report("employee_history", "Employee-wise Posting History", POST, filters=["rank", "service_status"],
        icon="history", order=80, description="Har employee ki tamam postings, kul dafa aur Police-15, Calling Center par kul muddat.")
def employee_history(request, f):
    qs = _base(f).with_posting().filter(stint_count__gte=1).prefetch_related("stints__from_unit", "stints__to_unit")
    if f.get("service_status"):
        qs = qs.filter(service_status=f["service_status"])
    rows = []
    for e in qs.order_by("rank__order", "name"):
        for n, s in enumerate(sorted(e.stints.all(), key=lambda s: s.posting_date), 1):
            rows.append([emp_link(e) if n == 1 else "", e.rank.name if n == 1 else "", n, fmt(s.posting_date),
                         s.from_unit or "", fmt(s.transfer_date) or "Present", s.to_unit or "", s.duration,
                         e.total_p15_text if n == 1 else ""])
    return Result(["Name", "Rank", "#", "Posted On", "From", "Transferred On", "To", "Stay", "Total"], rows)
