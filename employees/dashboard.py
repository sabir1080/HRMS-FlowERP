from datetime import timedelta

from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from core.models import Rank, Shift, SiteSetting

from .models import Employee, PostingStint, add_years


def employee_dashboard(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    site = SiteSetting.get()

    posted = Employee.objects.posted()
    posted_count = posted.count()
    arrivals = PostingStint.objects.filter(posting_date__gte=month_start, posting_date__lte=today).count()
    departures = PostingStint.objects.filter(transfer_date__gte=month_start, transfer_date__lte=today).count()

    # Retiring soon (or already past retirement age but still posted)
    horizon = today + timedelta(days=30 * site.retirement_alert_months)
    dob_to = add_years(horizon, -site.retirement_age)
    retiring = posted.filter(date_of_birth__lte=dob_to).count()

    incomplete = sum(1 for e in posted.only("photo", "mobile", "date_of_birth", "blood_group", "belt_no",
                                             "father_name", "emergency_mobile", "date_of_joining", "shift_id",
                                             "rank_id", "name") if e.missing_fields)

    sanctioned = sum(Rank.objects.values_list("sanctioned_strength", flat=True))

    def report_url(key, **params):
        from urllib.parse import urlencode
        url = reverse("report_view", args=[key])
        return f"{url}?{urlencode(params)}" if params else url

    kpis = [
        {"label": "Posted strength", "value": posted_count, "icon": "users", "tone": "primary",
         "hint": f"Sanctioned {sanctioned} · Vacant {max(sanctioned - posted_count, 0)}" if sanctioned else
                 "Police-15, Calling Center par mojooda nafri",
         "url": reverse("employee_list")},
        {"label": "Arrivals this month", "value": arrivals, "icon": "arrow-in", "tone": "good",
         "hint": f"{month_start:%B %Y}",
         "url": report_url("arrivals", date_from=month_start.isoformat(), date_to=today.isoformat())},
        {"label": "Departures this month", "value": departures, "icon": "arrow-out", "tone": "neutral",
         "hint": f"{month_start:%B %Y}",
         "url": report_url("departures", date_from=month_start.isoformat(), date_to=today.isoformat())},
        {"label": "Retiring soon", "value": retiring, "icon": "hourglass", "tone": "warning" if retiring else "neutral",
         "hint": f"Agle {site.retirement_alert_months} maheene mein", "url": report_url("retirement_due")},
        {"label": "Incomplete records", "value": incomplete, "icon": "alert", "tone": "serious" if incomplete else "neutral",
         "hint": "Photo, mobile, DOB waghaira missing", "url": report_url("incomplete")},
    ]

    rank_rows = list(Rank.objects.annotate(
        posted=Count("employees", filter=Q(employees__in=posted), distinct=True)
    ).filter(Q(posted__gt=0) | Q(sanctioned_strength__gt=0)).order_by("order", "name").values(
        "name", "posted", "sanctioned_strength"))
    shift_rows = list(Shift.objects.annotate(
        posted=Count("employees", filter=Q(employees__in=posted), distinct=True)
    ).filter(is_active=True).order_by("order", "name").values("id", "name", "posted", "color", "start_time", "end_time"))
    unassigned = posted.filter(shift__isnull=True).count()
    if unassigned:
        shift_rows.append({"name": "Unassigned", "posted": unassigned, "color": "#94a3b8"})
    max_rank = max([r["posted"] for r in rank_rows] + [r["sanctioned_strength"] for r in rank_rows] + [1])
    max_shift = max([r["posted"] for r in shift_rows] + [1])
    for r in rank_rows:
        r["pct"] = round(r["posted"] * 100 / max_rank, 1)
        r["sanc_pct"] = round(r["sanctioned_strength"] * 100 / max_rank, 1) if r["sanctioned_strength"] else None
    for r in shift_rows:
        r["pct"] = round(r["posted"] * 100 / max_shift, 1)
        r["share"] = round(r["posted"] * 100 / posted_count) if posted_count else 0

    # Recent movements (arrivals + departures)
    events = []
    for s in PostingStint.objects.select_related("employee__rank", "from_unit").order_by("-posting_date")[:8]:
        events.append({"date": s.posting_date, "type": "in", "emp": s.employee,
                       "text": f"from {s.from_unit}" if s.from_unit else "Aamad"})
    for s in PostingStint.objects.filter(transfer_date__isnull=False).select_related(
            "employee__rank", "to_unit").order_by("-transfer_date")[:8]:
        events.append({"date": s.transfer_date, "type": "out", "emp": s.employee,
                       "text": f"to {s.to_unit}" if s.to_unit else s.get_transfer_reason_display()})
    events.sort(key=lambda e: e["date"], reverse=True)

    panels = [
        {"template": "employees/panels/rank_strength.html", "width": "half", "order": 10,
         "context": {"rows": rank_rows}},
        {"template": "employees/panels/shift_strength.html", "width": "half", "order": 20,
         "context": {"rows": shift_rows, "total": posted_count}},
        {"template": "employees/panels/movements.html", "width": "full", "order": 30,
         "context": {"events": events[:10]}},
    ]
    return {"kpis": kpis, "panels": panels}
