from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from .models import LeaveApplication, LeaveEntry, LeaveType, LeaveYear, balances_for


def leave_dashboard(request):
    today = timezone.localdate()
    on_leave = list(LeaveApplication.objects.filter(status="approved", start_date__lte=today, end_date__gte=today)
                    .select_related("employee__rank", "leave_type").order_by("end_date"))
    by_type = {}
    for a in on_leave:
        by_type[a.leave_type.code] = by_type.get(a.leave_type.code, 0) + 1
    hint = " · ".join(f"{k} {v}" for k, v in by_type.items()) or "Aaj koi chhutti par nahi"
    kpis = [{"label": "Aaj chhutti par", "value": len(on_leave), "icon": "calendar",
             "tone": "warning" if on_leave else "neutral", "hint": hint, "url": reverse("leave_home")}]
    from core.features import is_enabled
    from core.permissions import can

    if is_enabled("leave_approval", request) and can(request.user, "approve"):
        from .services import pending_for

        n = pending_for(request.user).count()
        kpis.append({"label": "Approval ke muntazir", "value": n, "icon": "check",
                     "tone": "serious" if n else "neutral", "hint": "Aap ke faisle ki muntazir darkhwastein",
                     "url": reverse("leave_approvals")})
    return {
        "kpis": kpis,
        "panels": [{"template": "leaves/panels/on_leave.html", "width": "full", "order": 25,
                    "context": {"rows": on_leave[:10], "total": len(on_leave)}}],
    }


def leave_profile_tab(request, emp):
    bals = balances_for(emp)
    types = [{"type": t, "balance": bals.get(t.pk, 0)} for t in LeaveType.objects.filter(is_active=True)]
    year = LeaveYear.current()
    leaves = emp.leaves.select_related("leave_type").order_by("-start_date")[:15]
    taken = {}
    if year:
        for r in (emp.leaves.filter(status="approved", year=year).values("leave_type__code")
                  .annotate(s=Sum("days"))):
            taken[r["leave_type__code"]] = r["s"]
    for t in types:
        t["taken"] = taken.get(t["type"].code, 0)
    from core.features import is_enabled

    return {"emp": emp, "types": types, "leaves": leaves, "year": year,
            "count": emp.leaves.filter(status="approved").count(),
            "self_view": getattr(request.user, "employee_id", None) == emp.pk,
            "can_apply": is_enabled("leave_approval", request)}
