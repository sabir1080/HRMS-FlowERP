from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from . import services
from .models import AttendanceRecord, RosterEntry


def attendance_dashboard(request):
    d = timezone.localdate()
    summary, totals = services.strength_summary(d)
    present = sum(s["present"] for s in summary)
    planned = sum(s["planned"] - s["leave"] for s in summary)
    shortages = [s for s in summary if s["short"] or s["present_short"]]
    return {
        "kpis": [{"label": "Aaj ki haazri", "value": f"{present}/{planned}", "icon": "check",
                  "tone": "serious" if shortages else "good",
                  "hint": (f"{len(shortages)} shift mein nafri kam" if shortages else "Tamam shifts mein nafri poori"),
                  "url": reverse("attendance_home")}],
        "panels": [{"template": "attendance/panels/today.html", "width": "full", "order": 22,
                    "context": {"summary": summary, "d": d}}],
    }


def attendance_profile_tab(request, emp):
    today = timezone.localdate()
    start, end = services.month_bounds(today)
    month = list(AttendanceRecord.objects.filter(employee=emp, date__range=(start, end)).select_related("shift"))
    counts = {}
    for a in month:
        counts[a.status] = counts.get(a.status, 0) + 1
    upcoming = []
    roster = {r.date: r for r in RosterEntry.objects.filter(employee=emp, date__range=(today, today + timedelta(days=13)))
              .select_related("shift")}
    rot = getattr(emp, "rotation", None)
    codes = services.shift_by_code()
    leaves = services.leave_map([emp.pk], today, today + timedelta(days=13))
    for i in range(14):
        d = today + timedelta(days=i)
        sh, off = services.planned(emp, d, roster.get(d), rot, codes)
        upcoming.append({"d": d, "shift": sh, "off": off, "leave": leaves.get((emp.pk, d))})
    recent = AttendanceRecord.objects.filter(employee=emp).select_related("shift").order_by("-date")[:15]
    return {"emp": emp, "counts": counts, "month": start, "upcoming": upcoming, "recent": recent,
            "present": counts.get("P", 0) + counts.get("L", 0) + counts.get("D", 0)}
