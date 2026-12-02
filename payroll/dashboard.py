from django.urls import reverse
from django.utils import timezone

from core.permissions import can

from . import services
from .models import EmployeePay, PayrollRun


def payroll_dashboard(request):
    if not can(request.user, "payroll"):
        return {}
    today = timezone.localdate()
    run = PayrollRun.objects.filter(month=today.replace(day=1)).first()
    if run:
        t = run.totals()
        kpi = {"label": f"Payroll {today:%b %Y}", "value": f"Rs {t['net']:,}", "icon": "wallet",
               "tone": "good" if run.is_final else "warning",
               "hint": f"{t['count']} payslips · {'Finalized' if run.is_final else 'Draft'}",
               "url": reverse("payroll_run", args=[run.pk])}
    else:
        kpi = {"label": f"Payroll {today:%b %Y}", "value": "—", "icon": "wallet", "tone": "neutral",
               "hint": "Is mahine ka payroll abhi nahi bana", "url": reverse("payroll_home")}
    missing = services.missing_profiles(*services.month_bounds(today)).count()
    kpis = [kpi]
    if missing:
        kpis.append({"label": "Pay profile adhoore", "value": missing, "icon": "alert", "tone": "serious",
                     "hint": "Basic pay / profile mojood nahi", "url": reverse("pay_profiles") + "?show=missing"})
    return {"kpis": kpis}


def payroll_profile_tab(request, emp):
    own = getattr(request.user, "employee_id", None) == emp.pk
    if not (can(request.user, "payroll") or own):
        return {"denied": True}
    try:
        pay = emp.pay
    except EmployeePay.DoesNotExist:
        pay = None
    slips = emp.payslips.select_related("run").order_by("-run__month")
    if not can(request.user, "payroll"):
        slips = slips.filter(run__status="final")
    return {"pay": pay, "slips": list(slips[:12]), "emp": emp, "manage": can(request.user, "payroll")}
