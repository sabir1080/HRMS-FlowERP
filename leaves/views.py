from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from core import audit
from core.exports import xlsx_response
from core.features import feature_required, is_enabled
from core.permissions import action_required
from employees.models import Employee

from . import services
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .forms import (AdjustmentForm, ApprovalStepForm, CancelForm, LeaveApplicationForm, LeaveFilterForm,
                    LeaveTypeForm, SelfLeaveForm)
from .models import (ApprovalAction, ApprovalStep, LeaveApplication, LeaveEntry, LeaveType, LeaveYear, balance, balances_for,
                     num)


def _current_year_or_none():
    return LeaveYear.current()


def _year_banner(request):
    """Make sure the current leave year exists and its credits are up to date."""
    year = _current_year_or_none()
    if year is None:
        year = services.ensure_year(timezone.localdate().year)
    if year.is_open:
        services.run_credits(year)
    return year


# ------------------------------------------------------------------ home
@action_required("view")
@feature_required("leave")
def leave_home(request):
    year = _year_banner(request)
    today = timezone.localdate()
    on_leave = (LeaveApplication.objects.filter(status="approved", start_date__lte=today, end_date__gte=today)
                .select_related("employee__rank", "leave_type").order_by("end_date"))
    upcoming = (LeaveApplication.objects.filter(status="approved", start_date__gt=today,
                                                start_date__lte=today + timedelta(days=7))
                .select_related("employee__rank", "leave_type").order_by("start_date"))
    month_start = today.replace(day=1)
    types = list(LeaveType.objects.filter(is_active=True))
    type_stats = []
    for t in types:
        qs = LeaveApplication.objects.filter(status="approved", leave_type=t, year=year)
        days = qs.aggregate(s=Sum("days"))["s"] or 0
        type_stats.append({"type": t, "count": qs.count(), "days": days,
                           "today": sum(1 for a in on_leave if a.leave_type_id == t.pk)})
    recent = (LeaveApplication.objects.select_related("employee__rank", "leave_type", "created_by")
              .order_by("-created_at")[:8])
    pending_count = LeaveApplication.objects.filter(status="pending").count()
    missing_cert = LeaveApplication.objects.filter(status="approved", leave_type__requires_certificate=True,
                                                   certificate="", year=year).count()
    return render(request, "leaves/home.html", {
        "year": year, "on_leave": on_leave, "upcoming": upcoming, "type_stats": type_stats, "recent": recent,
        "month_count": LeaveApplication.objects.filter(status="approved", start_date__gte=month_start,
                                                       start_date__lte=today).count(),
        "missing_cert": missing_cert, "pending_count": pending_count, "today": today,
        "page_title": "Leave Management",
    })


# ------------------------------------------------------------------ register
def _filtered(request):
    form = LeaveFilterForm(request.GET or None)
    qs = LeaveApplication.objects.select_related("employee__rank", "leave_type", "year")
    data = form.cleaned_data if form.is_valid() else {}
    status = data.get("status") or "approved"
    if status != "all":
        qs = qs.filter(status=status)
    if data.get("q"):
        q = data["q"].strip()
        qs = qs.filter(Q(employee__name__icontains=q) | Q(employee__belt_no__iexact=q) | Q(order_no__icontains=q)
                       | Q(employee__cnic__icontains=q))
    if data.get("leave_type"):
        qs = qs.filter(leave_type=data["leave_type"])
    if data.get("year"):
        qs = qs.filter(year=data["year"])
    if data.get("date_from"):
        qs = qs.filter(end_date__gte=data["date_from"])
    if data.get("date_to"):
        qs = qs.filter(start_date__lte=data["date_to"])
    return form, qs.order_by("-start_date", "employee__name")


@action_required("view")
@feature_required("leave")
def leave_list(request):
    form, qs = _filtered(request)
    if request.GET.get("export") == "xlsx" and is_enabled("excel_export", request):
        rows = [[i, a.employee.belt_no, a.employee.rank.name, a.employee.name, a.leave_type.code, a.start_date,
                 a.end_date, float(a.days), a.order_no, a.order_date, a.sanctioned_by, a.reason,
                 a.get_status_display()] for i, a in enumerate(qs, 1)]
        audit.log("export", None, description=f"Leave register exported ({len(rows)} rows)")
        return xlsx_response("Leave Register", ["#", "Belt No", "Rank", "Name", "Type", "From", "To", "Days",
                                                "Order No", "Order Date", "Sanctioned By", "Reason", "Status"], rows)
    total_days = qs.aggregate(s=Sum("days"))["s"] or 0
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "leaves/list.html", {
        "form": form, "page_obj": page, "total_days": total_days, "querystring": params.urlencode(),
        "page_title": "Leave Register",
    })


# ------------------------------------------------------------------ create / edit / cancel
@action_required("edit")
@feature_required("leave")
def leave_form(request, pk=None):
    _year_banner(request)
    instance = get_object_or_404(LeaveApplication, pk=pk) if pk else None
    if instance and (not instance.is_active_request or not instance.year.is_open):
        messages.error(request, "Cancelled, rejected ya band saal ki chhutti edit nahi ho sakti.")
        return redirect("leave_list")
    initial = {}
    if not instance and request.GET.get("employee"):
        initial["employee"] = request.GET["employee"]
    approval_on = is_enabled("leave_approval", request)
    form = LeaveApplicationForm(request.POST or None, request.FILES or None, instance=instance, initial=initial,
                                approval_enabled=approval_on)
    if request.method == "POST" and form.is_valid():
        app = form.save(commit=False)
        if not instance and app.status == LeaveApplication.Status.PENDING:
            services.submit_application(app, request.user)
            step = app.current_step.name if app.current_step else "Admin"
            messages.success(request, f"{app.employee.name}: {app.leave_type.code} {num(app.days)} din ki darkhwast "
                                      f"approval ke liye bhej di gayi ({step}).")
            return redirect("leave_list" if "save_add" not in request.POST else "leave_create")
        services.save_application(app)
        after = getattr(app, "_balance_after", None)
        msg = f"{app.employee.name}: {app.leave_type.code} {num(app.days)} din darj ho gayi."
        if after is not None:
            msg += f" Baqi balance: {num(after)} din."
        if after is not None and after < 0:
            messages.warning(request, msg + " (Balance manfi ho gaya hai.)")
        else:
            messages.success(request, msg)
        if app.certificate_missing:
            messages.warning(request, f"{app.leave_type.name} ka certificate abhi upload nahi hua.")
        if "save_add" in request.POST:
            return redirect("leave_create")
        nxt = request.POST.get("next") or request.GET.get("next")
        if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
            return redirect(nxt)
        return redirect("leave_list")
    return render(request, "leaves/form.html", {
        "form": form, "object": instance, "types": LeaveType.objects.filter(is_active=True),
        "page_title": "Edit Leave" if instance else "New Leave Entry",
    })


@action_required("edit")
@feature_required("leave")
def leave_cancel(request, pk):
    app = get_object_or_404(LeaveApplication.objects.select_related("employee", "leave_type", "year"), pk=pk)
    form = CancelForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.cancel_application(app, form.cleaned_data["cancel_reason"])
            messages.success(request, f"Chhutti cancel ho gayi; {num(app.days)} din balance mein wapas aa gaye.")
            return redirect("leave_list")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    return render(request, "leaves/cancel.html", {"app": app, "form": form, "page_title": "Cancel Leave"})


# ------------------------------------------------------------------ approval workflow
def _can_see_application(user, app):
    from core.permissions import can

    return can(user, "view") or getattr(user, "employee_id", None) == app.employee_id or services.can_act(user, app) \
        or app.actions.filter(user=user).exists()


@login_required
@feature_required("leave")
def leave_detail(request, pk):
    app = get_object_or_404(LeaveApplication.objects.select_related(
        "employee__rank", "leave_type", "year", "current_step", "created_by"), pk=pk)
    if not _can_see_application(request.user, app):
        raise PermissionDenied
    can_decide = services.can_act(request.user, app)
    if request.method == "POST" and can_decide:
        remarks = request.POST.get("remarks", "").strip()
        try:
            if request.POST.get("decision") == "approve":
                final = services.approve(app, request.user, remarks)
                messages.success(request, "Chhutti manzoor ho gayi aur balance se kaat li gayi." if final
                                 else f"Approve ho gayi; ab {app.current_step.name} ke paas hai.")
            elif request.POST.get("decision") == "reject":
                if not remarks:
                    raise ValidationError("Reject karne ki wajah likhein.")
                services.reject(app, request.user, remarks)
                messages.success(request, "Darkhwast reject kar di gayi.")
            return redirect("leave_approvals")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    steps = services.steps_for(app) if app.status == "pending" else []
    bal = balance(app.employee, app.leave_type)
    return render(request, "leaves/detail.html", {
        "app": app, "actions": app.actions.select_related("user"), "steps": steps, "can_decide": can_decide,
        "balance": bal, "balance_after": bal - app.days if app.status == "pending" else None,
        "clashes": LeaveApplication.objects.filter(
            status="approved", start_date__lte=app.end_date, end_date__gte=app.start_date,
            employee__shift=app.employee.shift_id).exclude(pk=app.pk).select_related("employee__rank")[:10]
        if app.employee.shift_id else [],
        "page_title": "Leave Request",
    })


@action_required("approve")
@feature_required("leave", "leave_approval")
def leave_approvals(request):
    pending = list(services.pending_for(request.user).order_by("start_date"))
    done = (LeaveApplication.objects.filter(actions__user=request.user,
                                            actions__action__in=["approve", "reject"])
            .select_related("employee__rank", "leave_type").distinct().order_by("-updated_at")[:15])
    return render(request, "leaves/approvals.html", {"pending": pending, "done": done,
                                                    "page_title": "Leave Approvals"})


@action_required("settings")
@feature_required("leave")
def approval_steps(request):
    edit = get_object_or_404(ApprovalStep, pk=request.GET["edit"]) if request.GET.get("edit") else None
    if request.method == "POST" and request.POST.get("delete"):
        from core.usage import deactivated_message

        step = get_object_or_404(ApprovalStep, pk=request.POST["delete"])
        waiting = LeaveApplication.objects.filter(current_step=step, status=LeaveApplication.Status.PENDING).count()
        if waiting:
            messages.error(request, f"'{step.name}' par {waiting} darkhwast(ein) approval ka intezar kar rahi hain. "
                                    "Pehle unka faisla karein, phir level hatayein.")
        elif ApprovalAction.objects.filter(step=step).exists():
            step.is_active = False
            step.save(update_fields=["is_active"])
            messages.warning(request, deactivated_message(step, ["approval history"]))
        else:
            step.delete()
            messages.success(request, "Level hata diya gaya.")
        return redirect("leave_approval_steps")
    form = ApprovalStepForm(request.POST or None, instance=edit)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Approval level save ho gaya.")
        return redirect("leave_approval_steps")
    return render(request, "leaves/approval_steps.html", {
        "steps": ApprovalStep.objects.prefetch_related("approvers", "leave_types"), "form": form, "edit": edit,
        "page_title": "Leave Approval Chain"})


# ------------------------------------------------------------------ self-service
@action_required("self")
@feature_required("leave")
def my_leave_apply(request):
    emp = request.user.employee
    if not is_enabled("leave_approval", request):
        messages.error(request, "Online leave apply abhi band hai. Daftar se rabta karein.")
        return redirect("my_portal")
    _year_banner(request)
    form = SelfLeaveForm(request.POST or None, request.FILES or None, employee=emp)
    if request.method == "POST" and form.is_valid():
        app = form.save(commit=False)
        services.submit_application(app, request.user)
        step = app.current_step.name if app.current_step else "Admin"
        messages.success(request, f"Aap ki {app.leave_type.name} ({num(app.days)} din) ki darkhwast {step} ko "
                                  "bhej di gayi hai.")
        return redirect(f"{reverse('my_portal')}#leave")
    bals = balances_for(emp)
    return render(request, "leaves/my_apply.html", {
        "form": form, "emp": emp, "types": LeaveType.objects.filter(is_active=True),
        "balances": [{"t": t, "b": bals.get(t.pk, 0)} for t in LeaveType.objects.filter(is_active=True)],
        "page_title": "Leave Apply"})


@action_required("self")
@feature_required("leave")
def my_leave_cancel(request, pk):
    app = get_object_or_404(LeaveApplication, pk=pk, employee=request.user.employee, status="pending")
    if request.method == "POST":
        services.cancel_application(app, "Applicant ne khud wapas li")
        messages.success(request, "Darkhwast wapas le li gayi.")
    return redirect(f"{reverse('my_portal')}#leave")


@action_required("view")
@feature_required("leave")
def balance_api(request):
    """Live balance shown on the leave form."""
    try:
        emp = Employee.objects.get(pk=request.GET.get("employee"))
    except (Employee.DoesNotExist, ValueError, TypeError):
        return JsonResponse({"balances": []})
    bals = balances_for(emp)
    rows = [{"id": t.pk, "code": t.code, "name": t.name, "color": t.color, "balance": float(bals.get(t.pk, 0))}
            for t in LeaveType.objects.filter(is_active=True, gender__in=["", emp.gender])]
    last = emp.leaves.filter(status="approved").select_related("leave_type").first()
    return JsonResponse({"balances": rows, "last": f"{last.leave_type.code} {last.start_date:%d-%m-%Y} se "
                                                    f"{last.end_date:%d-%m-%Y} ({num(last.days)} din)" if last else ""})


# ------------------------------------------------------------------ balances
@action_required("view")
@feature_required("leave")
def balance_list(request):
    _year_banner(request)
    types = list(LeaveType.objects.filter(is_active=True))
    emps = Employee.objects.posted().select_related("rank", "shift").order_by("rank__order", "name")
    q = request.GET.get("q", "").strip()
    if q:
        emps = emps.filter(Q(name__icontains=q) | Q(belt_no__iexact=q))
    sums = {}
    for r in LeaveEntry.objects.filter(employee__in=emps).values("employee", "leave_type").annotate(s=Sum("days")):
        sums[(r["employee"], r["leave_type"])] = r["s"]
    # None = this leave type is not for this employee (e.g. Maternity for a male employee): shown as "—".
    rows = [{"emp": e, "bals": [sums.get((e.pk, t.pk), Decimal(0)) if t.gender in ("", e.gender) else None
                                for t in types]} for e in emps]
    if request.GET.get("export") == "xlsx" and is_enabled("excel_export", request):
        data = [[i, r["emp"].belt_no, r["emp"].rank.name, r["emp"].name] +
                [float(b) if b is not None else "" for b in r["bals"]]
                for i, r in enumerate(rows, 1)]
        return xlsx_response("Leave Balances", ["#", "Belt No", "Rank", "Name"] + [t.code for t in types], data)
    return render(request, "leaves/balances.html", {"rows": rows, "types": types, "q": q,
                                                   "page_title": "Leave Balances"})


@action_required("view")
@feature_required("leave")
def leave_card(request, emp_pk):
    emp = get_object_or_404(Employee.objects.select_related("rank"), pk=emp_pk)
    years = list(LeaveYear.objects.all())
    year = None
    if request.GET.get("year"):
        year = LeaveYear.objects.filter(pk=request.GET["year"]).first()
    year = year or LeaveYear.current() or (years[0] if years else None)
    cards = _card_data(emp, year)
    return render(request, "leaves/card.html", {"emp": emp, "year": year, "years": years, "cards": cards,
                                               "page_title": f"Leave Card — {emp.name}"})


def _card_data(emp, year):
    cards = []
    if year is None:
        return cards
    for t in LeaveType.objects.all():
        entries = list(LeaveEntry.objects.filter(employee=emp, leave_type=t, year=year)
                       .select_related("application").order_by("date", "id"))
        before = LeaveEntry.objects.filter(employee=emp, leave_type=t, date__lt=year.start_date).exclude(
            year=year).aggregate(s=Sum("days"))["s"] or Decimal(0)
        if not entries and before == 0 and (not t.is_active or t.gender not in ("", emp.gender)):
            continue
        running = before
        lines = []
        for e in entries:
            running += e.days
            lines.append({"e": e, "running": running})
        credited = sum((e.days for e in entries if e.days > 0), Decimal(0))
        availed = -sum((e.days for e in entries if e.kind == LeaveEntry.Kind.AVAILED), Decimal(0))
        lapsed = -sum((e.days for e in entries if e.kind == LeaveEntry.Kind.LAPSE), Decimal(0))
        cards.append({"type": t, "opening": before, "credited": credited, "availed": availed, "lapsed": lapsed,
                      "closing": running, "lines": lines})
    return cards


# ------------------------------------------------------------------ opening balances & adjustments
@action_required("delete")
@feature_required("leave")
def opening_balances(request):
    year = _year_banner(request)
    types = list(LeaveType.objects.filter(is_active=True))
    emps = list(Employee.objects.posted().select_related("rank").order_by("rank__order", "name"))
    existing = {(e.employee_id, e.leave_type_id): e.days for e in LeaveEntry.objects.filter(kind="opening")}
    if request.method == "POST":
        changed, errors = 0, 0
        with transaction.atomic():
            for e in emps:
                for t in types:
                    key = f"ob_{e.pk}_{t.pk}"
                    raw = request.POST.get(key, "").strip()
                    try:
                        val = Decimal(raw) if raw else Decimal(0)
                    except InvalidOperation:
                        errors += 1
                        continue
                    if val != existing.get((e.pk, t.pk), Decimal(0)):
                        services.set_opening_balance(e, t, val, LeaveYear.objects.order_by("year").first() or year)
                        changed += 1
        if errors:
            messages.error(request, f"{errors} khano mein ghalat number tha, woh save nahi hue.")
        messages.success(request, f"{changed} opening balance save ho gaye.")
        return redirect("leave_opening")
    rows = [{"emp": e, "cells": [{"name": f"ob_{e.pk}_{t.pk}", "value": existing.get((e.pk, t.pk), "")}
                                  for t in types]} for e in emps]
    return render(request, "leaves/opening.html", {"rows": rows, "types": types, "year": year,
                                                  "page_title": "Opening Balances"})


@action_required("delete")
@feature_required("leave")
def adjustment(request):
    form = AdjustmentForm(request.POST or None, initial={"employee": request.GET.get("employee")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            services.add_adjustment(d["employee"], d["leave_type"], d["days"], d["date"], d["remarks"])
            sign = "+" if d["days"] > 0 else ""
            messages.success(request, f"{d['employee'].name}: {d['leave_type'].code} {sign}{num(d['days'])} "
                                      "din adjust ho gaye.")
            return redirect("leave_card", emp_pk=d["employee"].pk)
        except ValidationError as e:
            form.add_error(None, e)
    return render(request, "leaves/adjust.html", {"form": form, "page_title": "Balance Adjustment"})


# ------------------------------------------------------------------ settings: types & years
@action_required("settings")
@feature_required("leave")
def leave_types(request):
    edit = get_object_or_404(LeaveType, pk=request.GET["edit"]) if request.GET.get("edit") else None
    if request.GET.get("new"):
        edit = None
    if request.method == "POST" and request.POST.get("delete"):
        t = get_object_or_404(LeaveType, pk=request.POST["delete"])
        if t.entries.exists() or t.applications.exists():
            # Has ledger history: hide it instead of deleting so balances and leave cards stay correct.
            if t.is_active:
                t.is_active = False
                t.save(update_fields=["is_active"])
            messages.warning(request, f"'{t.name}' ka record (chhutti / balance) mojood hai, is liye delete ki jagah "
                                      "Inactive kar di gayi. Edit karke 'Active' tick karein to wapas aa jayegi.")
        else:
            name = t.name
            t.delete()
            messages.success(request, f"Leave type '{name}' delete ho gayi.")
        return redirect("leave_types")
    form = LeaveTypeForm(request.POST or None, instance=edit)
    if request.method == "POST" and form.is_valid():
        t = form.save()
        messages.success(request, f"Leave type '{t.name}' save ho gayi. Naye qawaid aage ki entries par lagenge.")
        return redirect("leave_types")
    return render(request, "leaves/types.html", {"types": LeaveType.objects.all(), "form": form, "edit": edit,
                                                "show_form": bool(edit or request.GET.get("new") or form.errors),
                                                "page_title": "Leave Types & Rules"})


@action_required("settings")
@feature_required("leave")
def leave_years(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "open":
            try:
                y = int(request.POST.get("year"))
                year = services.ensure_year(y)
                n = services.run_credits(year)
                messages.success(request, f"{year} open ho gaya; {n} credits lagaye gaye.")
            except (TypeError, ValueError):
                messages.error(request, "Sahi saal likhein.")
        elif action == "credits":
            year = get_object_or_404(LeaveYear, pk=request.POST.get("pk"))
            n = services.run_credits(year)
            messages.success(request, f"{n} naye credits lagaye gaye." if n else "Tamam credits pehle se lag chuke hain.")
        return redirect("leave_years")
    years = []
    for y in LeaveYear.objects.all():
        agg = LeaveEntry.objects.filter(year=y)
        years.append({"y": y,
                      "credited": agg.filter(kind="credit").aggregate(s=Sum("days"))["s"] or 0,
                      "availed": -(agg.filter(kind="availed").aggregate(s=Sum("days"))["s"] or 0),
                      "lapsed": -(agg.filter(kind="lapse").aggregate(s=Sum("days"))["s"] or 0),
                      "leaves": y.applications.filter(status="approved").count()})
    return render(request, "leaves/years.html", {"years": years, "next_year": timezone.localdate().year + 1,
                                                "page_title": "Leave Years"})


@action_required("settings")
@feature_required("leave")
def year_close(request, pk):
    year = get_object_or_404(LeaveYear, pk=pk)
    rows = services.closing_preview(year)
    can_close = year.is_open and timezone.localdate() > year.end_date
    if request.method == "POST" and request.POST.get("confirm") == str(year.year):
        try:
            lapses, nxt = services.close_year(year, request.user)
            audit.log("other", year, description=f"Year-end closing {year.year}: {lapses} lapse entries")
            messages.success(request, f"{year} band ho gaya. {lapses} lapse entries bani. {nxt} open hai.")
            return redirect("leave_years")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    elif request.method == "POST":
        messages.error(request, f"Tasdeeq ke liye saal ({year.year}) likhein.")
    totals = {"lapse": sum(r["lapse"] for r in rows), "carry": sum(r["carry"] for r in rows)}
    return render(request, "leaves/year_close.html", {"year": year, "rows": rows, "can_close": can_close,
                                                     "totals": totals, "page_title": f"Year-end Closing {year.year}"})
