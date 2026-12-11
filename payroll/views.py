from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import audit
from core.exports import xlsx_response
from core.features import feature_required, is_enabled
from core.permissions import action_required, can
from employees.models import Employee

from . import services
from .forms import (AdjustmentLineForm, EmployeePayForm, PayHeadForm, PayScaleForm, PaySettingForm, RunCreateForm)
from .models import EmployeePay, EmployeePayHead, PayHead, PayrollRun, PayScale, PaySetting, Payslip, PayslipLine


# ------------------------------------------------------------------ home / runs
@action_required("payroll")
@feature_required("payroll")
def payroll_home(request):
    form = RunCreateForm(request.POST or None, initial={"month": timezone.localdate().strftime("%Y-%m")})
    if request.method == "POST" and form.is_valid():
        month = form.cleaned_data["month"]
        run, created = PayrollRun.objects.get_or_create(month=month)
        if created:
            n = services.generate(run)
            messages.success(request, f"{month:%B %Y} ka payroll ban gaya: {n} payslips.")
        else:
            messages.info(request, f"{month:%B %Y} ka payroll pehle se mojood hai.")
        return redirect("payroll_run", run.pk)
    runs = [{"run": r, "t": r.totals()} for r in PayrollRun.objects.all()[:24]]
    start, end = services.month_bounds(timezone.localdate())
    return render(request, "payroll/home.html", {
        "form": form, "runs": runs, "missing": services.missing_profiles(start, end)[:50],
        "profiles": EmployeePay.objects.filter(on_payroll=True).count(),
        "page_title": "Payroll"})


@action_required("payroll")
@feature_required("payroll")
def run_detail(request, pk):
    run = get_object_or_404(PayrollRun, pk=pk)
    slips = list(run.payslips.select_related("employee__rank").prefetch_related("lines"))
    q = request.GET.get("q", "").strip()
    if q:
        ql = q.lower()
        slips = [s for s in slips if ql in s.employee.name.lower() or ql == (s.employee.belt_no or "").lower()]
    # salary sheet columns = every head code that appears in this run
    codes = {"allowance": [], "deduction": []}
    names = {}
    for s in slips:
        for ln in s.lines.all():
            if ln.code not in codes[ln.kind]:
                codes[ln.kind].append(ln.code)
                names[ln.code] = ln.name
    rows = []
    col_totals = {c: 0 for c in codes["allowance"] + codes["deduction"]}
    for s in slips:
        amounts = {}
        for ln in s.lines.all():
            amounts[ln.code] = amounts.get(ln.code, 0) + ln.amount
        for c in col_totals:
            col_totals[c] += amounts.get(c, 0)
        rows.append({"s": s, "a": [amounts.get(c, 0) for c in codes["allowance"]],
                     "d": [amounts.get(c, 0) for c in codes["deduction"]]})
    totals = run.totals()
    if request.GET.get("export") == "xlsx" and is_enabled("excel_export", request):
        cols = (["#", "Belt No", "Rank", "BPS", "Name", "Payable days"] + [names[c] for c in codes["allowance"]]
                + ["Gross"] + [names[c] for c in codes["deduction"]] + ["Deductions", "Net", "Bank", "Account"])
        data = [[i, r["s"].employee.belt_no, r["s"].rank_name, r["s"].bps, r["s"].employee.name,
                 float(r["s"].payable_days)] + r["a"] + [r["s"].gross] + r["d"] +
                [r["s"].total_deductions, r["s"].net, r["s"].bank_name, r["s"].account_no]
                for i, r in enumerate(rows, 1)]
        data.append(["", "", "", "", "TOTAL", ""] + [col_totals[c] for c in codes["allowance"]] + [totals["gross"]]
                    + [col_totals[c] for c in codes["deduction"]] + [totals["deductions"], totals["net"], "", ""])
        audit.log("export", None, description=f"Salary sheet exported: {run}")
        return xlsx_response(f"Salary Sheet {run.month:%B %Y}", cols, data, subtitle=f"{run.month:%B %Y}")
    return render(request, "payroll/run.html", {
        "run": run, "rows": rows, "a_cols": [(c, names[c]) for c in codes["allowance"]],
        "d_cols": [(c, names[c]) for c in codes["deduction"]],
        "a_totals": [col_totals[c] for c in codes["allowance"]],
        "d_totals": [col_totals[c] for c in codes["deduction"]],
        "totals": totals, "q": q, "can_final": can(request.user, "payroll_final"),
        "negative": [s for s in slips if s.net < 0],
        "missing": services.missing_profiles(*services.month_bounds(run.month)),
        "page_title": f"Payroll: {run.month:%B %Y}"})


@action_required("payroll")
@feature_required("payroll")
@require_POST
def run_action(request, pk):
    run = get_object_or_404(PayrollRun, pk=pk)
    act = request.POST.get("action")
    if act == "regenerate":
        if run.is_final:
            messages.error(request, "Finalized payroll dobara generate nahi ho sakta. Pehle reopen karein.")
        else:
            n = services.generate(run)
            messages.success(request, f"Payroll dobara bana: {n} payslips. Haath se dali entries mehfooz hain.")
    elif act in ("finalize", "reopen", "delete"):
        if not can(request.user, "payroll_final"):
            raise PermissionDenied
        if act == "finalize":
            if not run.payslips.exists():
                messages.error(request, "Khali payroll finalize nahi ho sakta.")
            else:
                services.finalize(run, request.user)
                audit.log("other", run, description=f"Payroll finalized: {run}")
                messages.success(request, f"{run.month:%B %Y} ka payroll finalize ho gaya. Payslips officials ko "
                                          "My Portal mein nazar aayengi.")
        elif act == "reopen":
            if not request.user.is_super_admin:
                raise PermissionDenied
            services.reopen(run)
            audit.log("other", run, description=f"Payroll reopened: {run}")
            messages.warning(request, f"{run.month:%B %Y} ka payroll dobara draft ho gaya.")
        elif act == "delete":
            if run.is_final:
                messages.error(request, "Finalized payroll delete nahi ho sakta.")
            else:
                label = str(run)
                run.delete()
                messages.success(request, f"{label} delete ho gaya.")
                return redirect("payroll_home")
    return redirect("payroll_run", run.pk)


# ------------------------------------------------------------------ payslip
def _can_see_slip(user, slip):
    if can(user, "payroll"):
        return True
    return (can(user, "self") and user.employee_id == slip.employee_id and slip.run.is_final)


@feature_required("payroll")
def payslip_detail(request, pk):
    if not request.user.is_authenticated:
        return redirect(f"{reverse('login')}?next={request.path}")
    slip = get_object_or_404(Payslip.objects.select_related("run", "employee__rank", "employee__pay"), pk=pk)
    if not _can_see_slip(request.user, slip):
        raise PermissionDenied
    return render(request, "payroll/payslip.html", {
        "slip": slip, "form": AdjustmentLineForm(), "setting": PaySetting.get(),
        "editable": can(request.user, "payroll") and not slip.run.is_final,
        "page_title": f"Payslip: {slip.employee.name}"})


@action_required("payroll")
@feature_required("payroll")
@require_POST
def payslip_line(request, pk):
    slip = get_object_or_404(Payslip.objects.select_related("run"), pk=pk)
    if slip.run.is_final:
        messages.error(request, "Finalized payroll ki payslip nahi badli ja sakti.")
        return redirect("payslip_detail", pk)
    if request.POST.get("delete"):
        slip.lines.filter(pk=request.POST["delete"], manual=True).delete()
        messages.success(request, "Entry hata di gayi.")
    else:
        form = AdjustmentLineForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            PayslipLine.objects.create(payslip=slip, code="ADJ", name=d["name"], kind=d["kind"], amount=d["amount"],
                                       manual=True, order=900)
            audit.log("other", slip, description=f"Payslip adjustment: {d['name']} Rs {d['amount']}")
            messages.success(request, "Entry shamil ho gayi.")
        else:
            messages.error(request, "Entry durust nahi: tafseel aur raqam dein.")
    slip.recompute()
    return redirect("payslip_detail", pk)


# ------------------------------------------------------------------ pay profiles
@action_required("payroll")
@feature_required("payroll")
def profiles(request):
    q = request.GET.get("q", "").strip()
    show = request.GET.get("show", "posted")
    emps = Employee.objects.select_related("rank", "pay").order_by("rank__order", "name")
    if show == "posted":
        emps = emps.posted()
    elif show == "missing":
        emps = emps.posted().filter(Q(pay__isnull=True) | Q(pay__basic_pay=0) |
                                    Q(pay__payment_mode="bank", pay__account_no=""))
    if q:
        emps = emps.filter(Q(name__icontains=q) | Q(belt_no__iexact=q) | Q(cnic__icontains=q))
    scales = {s.bps: s for s in PayScale.objects.all()}
    rows = []
    for e in emps:
        try:
            pay = e.pay
        except EmployeePay.DoesNotExist:
            pay = None
        scale = scales.get(e.effective_bps)
        rows.append({"emp": e, "pay": pay, "stage": scale.stage_of(pay.basic_pay) if scale and pay else None})
    return render(request, "payroll/profiles.html", {"rows": rows, "q": q, "show": show,
                                                     "page_title": "Pay Profiles"})


@action_required("payroll")
@feature_required("payroll")
def profile_edit(request, emp_pk):
    emp = get_object_or_404(Employee.objects.select_related("rank"), pk=emp_pk)
    try:
        pay = emp.pay
    except EmployeePay.DoesNotExist:
        pay = EmployeePay(employee=emp)
    scale = PayScale.objects.filter(bps=emp.effective_bps).first()
    if not pay.pk and scale:
        pay.basic_pay = scale.minimum
    form = EmployeePayForm(request.POST or None, instance=pay)
    heads = list(PayHead.objects.filter(is_active=True))
    overrides = {o.head_id: o for o in pay.overrides.all()} if pay.pk else {}
    head_rows = []
    errors = False
    for h in heads:
        o = overrides.get(h.pk)
        raw = request.POST.get(f"h_{h.pk}", "").strip() if request.method == "POST" else (
            "" if not o or o.amount is None else str(o.amount))
        excluded = (request.POST.get(f"x_{h.pk}") == "1") if request.method == "POST" else bool(o and o.excluded)
        err = ""
        if raw and not raw.isdigit():
            err, errors = "Sirf raqam (Rs)", True
        basic = form.instance.basic_pay or 0
        head_rows.append({"h": h, "raw": raw, "excluded": excluded, "err": err,
                          "applies": h.applies_to_bps(emp.effective_bps),
                          "default": h.default_amount(basic) if h.calc != "manual" else None})
    if request.method == "POST" and form.is_valid() and not errors:
        pay = form.save()
        for r in head_rows:
            h = r["h"]
            if r["raw"] or r["excluded"]:
                EmployeePayHead.objects.update_or_create(pay=pay, head=h, defaults={
                    "amount": int(r["raw"]) if r["raw"] else None, "excluded": r["excluded"]})
            else:
                EmployeePayHead.objects.filter(pay=pay, head=h).delete()
        messages.success(request, f"{emp.name} ka pay profile save ho gaya.")
        return redirect(request.POST.get("next") or "pay_profiles")
    return render(request, "payroll/profile_form.html", {
        "emp": emp, "form": form, "head_rows": head_rows, "scale": scale,
        "stage": scale.stage_of(pay.basic_pay) if scale and pay.basic_pay else None,
        "next": request.GET.get("next", ""), "page_title": f"Pay Profile: {emp.name}"})


@action_required("settings")
@feature_required("payroll")
def increment(request):
    pays = (EmployeePay.objects.filter(on_payroll=True, employee__service_status="active")
            .select_related("employee__rank").order_by("employee__rank__order", "employee__name"))
    scales = {s.bps: s for s in PayScale.objects.all()}
    rows = []
    for p in pays:
        s = scales.get(p.employee.effective_bps)
        rows.append({"pay": p, "scale": s, "new": s.next_basic(p.basic_pay) if s else None})
    if request.method == "POST":
        ids = [int(x) for x in request.POST.getlist("pay") if x.isdigit()]
        done, at_max, no_scale = services.apply_increment(pays.filter(pk__in=ids))
        messages.success(request, f"Annual increment laga: {done} employees. {at_max} scale ke maximum par, "
                                  f"{no_scale} ka pay scale mojood nahi.")
        return redirect("pay_profiles")
    return render(request, "payroll/increment.html", {"rows": rows, "page_title": "Annual Increment"})


# ------------------------------------------------------------------ settings
@action_required("settings")
@feature_required("payroll")
def heads(request):
    edit = get_object_or_404(PayHead, pk=request.GET["edit"]) if request.GET.get("edit") else None
    setting = PaySetting.get()
    if request.method == "POST" and request.POST.get("form") == "setting":
        sform = PaySettingForm(request.POST, instance=setting)
        if sform.is_valid():
            sform.save()
            messages.success(request, "Payroll qawaid save ho gaye.")
            return redirect("pay_heads")
    else:
        sform = PaySettingForm(instance=setting)
    if request.method == "POST" and request.POST.get("delete"):
        h = get_object_or_404(PayHead, pk=request.POST["delete"])
        if PayslipLine.objects.filter(head=h).exists():
            # Already used on payslips: keep it for history, just switch it off.
            if h.is_active:
                h.is_active = False
                h.save(update_fields=["is_active"])
            messages.warning(request, f"'{h.name}' purani payslips mein istemal ho chuka hai, is liye delete ki jagah "
                                      "Inactive kar diya gaya. Edit karke 'Active' tick karein to wapas aa jayega.")
        else:
            h.delete()
            messages.success(request, f"'{h.name}' hata diya gaya.")
        return redirect("pay_heads")
    form = PayHeadForm(request.POST if request.POST.get("form") == "head" else None, instance=edit)
    if request.method == "POST" and request.POST.get("form") == "head" and form.is_valid():
        form.save()
        messages.success(request, "Pay head save ho gaya.")
        return redirect("pay_heads")
    return render(request, "payroll/heads.html", {
        "heads": PayHead.objects.all(), "form": form, "edit": edit, "sform": sform,
        "show_form": edit is not None or request.GET.get("new") or form.is_bound,
        "page_title": "Pay Heads"})


@action_required("settings")
@feature_required("payroll")
def scales(request):
    edit = get_object_or_404(PayScale, pk=request.GET["edit"]) if request.GET.get("edit") else None
    if request.method == "POST" and request.POST.get("delete"):
        get_object_or_404(PayScale, pk=request.POST["delete"]).delete()
        messages.success(request, "Pay scale hata diya gaya.")
        return redirect("pay_scales")
    form = PayScaleForm(request.POST or None, instance=edit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Pay scale save ho gaya.")
        return redirect("pay_scales")
    return render(request, "payroll/scales.html", {"scales": PayScale.objects.all(), "form": form, "edit": edit,
                                                   "page_title": "Pay Scales (BPS)"})
