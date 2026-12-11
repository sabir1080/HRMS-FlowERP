from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from core import audit
from core.exports import xlsx_response
from core.features import feature_required, is_enabled, request_features
from core.permissions import action_required
from core.registry import PROFILE_TABS

from .forms import EmployeeFilterForm, EmployeeForm, PostingForm, StintEditForm, TransferForm
from .models import Employee, PostingStint


def _filtered_employees(request):
    form = EmployeeFilterForm(request.GET or None, initial={"posting": "posted"})
    qs = Employee.objects.with_posting().select_related("rank", "shift", "branch", "work_nature")
    data = form.cleaned_data if form.is_valid() else {}
    posting = data.get("posting") or "posted"
    if posting == "posted":
        qs = qs.filter(is_posted=True)
    elif posting == "transferred":
        qs = qs.filter(is_posted=False)
    if data.get("q"):
        q = data["q"].strip()
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = Q(name__icontains=q) | Q(father_name__icontains=q) | Q(belt_no__iexact=q) | \
            Q(personnel_no__iexact=q) | Q(cnic__icontains=q)
        if len(digits) >= 4:
            cond |= Q(mobile__contains=digits[-7:]) | Q(cnic__contains=digits) | Q(alternate_mobile__contains=digits[-7:])
        qs = qs.filter(cond)
    for field in ("rank", "branch", "work_nature", "shift", "service_status"):
        if data.get(field):
            qs = qs.filter(**{field: data[field]})
    if data.get("deputed_from"):
        qs = qs.filter(stints__transfer_date__isnull=True, stints__from_unit=data["deputed_from"])
    return form, qs.order_by("rank__order", "name")


@action_required("view")
@feature_required("employees")
def employee_list(request):
    form, qs = _filtered_employees(request)
    if request.GET.get("export") == "xlsx" and is_enabled("excel_export", request):
        rows = [[i, e.belt_no, e.rank.name, e.name, e.father_name, e.cnic, e.mobile, e.alternate_mobile,
                 e.branch or "", e.work_nature or "", e.shift or "", e.deputed_from, e.current_posting_date, e.get_service_status_display()]
                for i, e in enumerate(qs, 1)]
        audit.log("export", None, description=f"Employee list exported ({len(rows)} rows)")
        return xlsx_response("Employee List", ["#", "Belt No", "Rank", "Name", "Father Name", "CNIC", "Contact 1",
                                               "Contact 2", "Branch", "Nature of Work", "Shift", "Unit",
                                               "Police-15 Joining Date", "Status"], rows)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "employees/list.html", {
        "form": form, "page_obj": page, "total": page.paginator.count, "querystring": params.urlencode(),
        "page_title": "Employees",
    })


@action_required("view")
@feature_required("employees")
def employee_detail(request, pk):
    emp = get_object_or_404(Employee.objects.select_related("rank", "shift", "branch", "work_nature", "created_by", "updated_by"), pk=pk)
    stints = emp.stints.select_related("from_unit", "to_unit").order_by("-posting_date")
    enabled = request_features(request)
    module_tabs = []
    for tab in PROFILE_TABS:
        if tab.key in enabled:
            ctx = tab.func(request, emp) or {}
            module_tabs.append({"id": tab.tab_id, "label": tab.label, "icon": tab.icon,
                                "template": tab.template, "ctx": ctx, "count": ctx.get("count")})
    return render(request, "employees/detail.html", {
        "emp": emp, "stints": stints, "current": emp.current_stint,
        "contact_history": emp.contact_history.select_related("changed_by")[:20],
        "module_tabs": module_tabs, "page_title": emp.name,
    })


@action_required("edit")
@feature_required("employees")
def employee_create(request):
    form = EmployeeForm(request.POST or None, request.FILES or None)
    posting_form = PostingForm(request.POST or None, prefix="post")
    if request.method == "POST" and all([form.is_valid(), posting_form.is_valid()]):
        with transaction.atomic():
            emp = form.save()
            stint = posting_form.save(commit=False)
            stint.employee = emp
            stint.full_clean()
            stint.save()
        messages.success(request, f"'{emp.name}' ka record ban gaya aur Police-15, Calling Center par posting darj ho gayi.")
        if "save_add" in request.POST:
            return redirect("employee_create")
        return redirect("employee_detail", pk=emp.pk)
    return render(request, "employees/form.html", {
        "form": form, "posting_form": posting_form, "page_title": "New Employee",
    })


@action_required("edit")
@feature_required("employees")
def employee_update(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    form = EmployeeForm(request.POST or None, request.FILES or None, instance=emp)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Record update ho gaya.")
        return redirect("employee_detail", pk=emp.pk)
    return render(request, "employees/form.html", {"form": form, "emp": emp, "page_title": f"Edit — {emp.name}"})


@action_required("delete")
@feature_required("employees")
def employee_delete(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    links = employee_links(emp)
    if links:
        if request.method == "POST":
            messages.error(request, "Yeh employee doosre records ke saath munsalik hai, delete nahi ho sakta.")
    elif request.method == "POST":
        if request.POST.get("confirm_cnic", "").strip() != emp.cnic:
            messages.error(request, "Tasdeeq ke liye sahi CNIC likhein.")
        else:
            name = emp.name
            emp.delete()
            messages.success(request, f"'{name}' ka record delete kar diya gaya.")
            return redirect("employee_list")
    return render(request, "employees/confirm_delete.html", {"emp": emp, "links": links,
                                                            "page_title": "Delete Employee"})


def _sync_login(request, emp):
    from accounts.services import sync_login_with_posting

    msg = sync_login_with_posting(emp)
    if msg:
        messages.info(request, msg)


def employee_links(emp):
    """Records that keep an employee from being deleted (leaves, attendance, payslips, login account...).

    Postings, mobile history, roster plan, rotation, pay profile and automatic leave credits belong to the
    employee record itself and go with it.
    """
    from attendance.models import EmployeeRotation, RosterEntry
    from core.usage import linked_records
    from leaves.models import LeaveEntry
    from payroll.models import EmployeePay

    from .models import ContactHistory

    return linked_records(emp, ignore=(PostingStint, ContactHistory, EmployeeRotation, RosterEntry, EmployeePay,
                                       LeaveEntry))


# ------------------------------------------------------------------ Postings / transfers
@action_required("edit")
@feature_required("employees", "postings")
def stint_create(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    if emp.current_stint:
        messages.warning(request, "Yeh employee pehle se posted hai. Nayi posting se pehle transfer darj karein.")
        return redirect("employee_detail", pk=emp.pk)
    form = PostingForm(request.POST or None, instance=PostingStint(employee=emp))
    if request.method == "POST" and form.is_valid():
        form.save()
        if emp.service_status == Employee.ServiceStatus.SUSPENDED:
            emp.service_status = Employee.ServiceStatus.ACTIVE
            emp.save()
        messages.success(request, f"'{emp.name}' ki Police-15, Calling Center par nayi posting darj ho gayi.")
        _sync_login(request, emp)
        return redirect("employee_detail", pk=emp.pk)
    return render(request, "employees/stint_form.html", {
        "form": form, "emp": emp, "mode": "posting", "page_title": "New Posting (Aamad)"})


@action_required("edit")
@feature_required("employees", "postings")
def stint_transfer(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    stint = emp.current_stint
    if not stint:
        messages.warning(request, "Is employee ki koi khuli posting nahi hai.")
        return redirect("employee_detail", pk=emp.pk)
    form = TransferForm(request.POST or None, instance=stint)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            stint = form.save()
            new_status = PostingStint.REASON_TO_STATUS.get(stint.transfer_reason)
            if new_status and emp.service_status != new_status:
                emp.service_status = new_status
                emp.save()
        messages.success(request, f"'{emp.name}' ka transfer / rawangi darj ho gayi.")
        _sync_login(request, emp)
        return redirect("employee_detail", pk=emp.pk)
    return render(request, "employees/stint_form.html", {
        "form": form, "emp": emp, "stint": stint, "mode": "transfer", "page_title": "Transfer (Rawangi)"})


@action_required("edit")
@feature_required("employees", "postings")
def stint_edit(request, pk):
    stint = get_object_or_404(PostingStint.objects.select_related("employee"), pk=pk)
    form = StintEditForm(request.POST or None, instance=stint)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Posting record theek kar diya gaya.")
        _sync_login(request, stint.employee)
        return redirect("employee_detail", pk=stint.employee_id)
    return render(request, "employees/stint_form.html", {
        "form": form, "emp": stint.employee, "stint": stint, "mode": "edit", "page_title": "Edit Posting Record"})


@action_required("delete")
@feature_required("employees", "postings")
def stint_delete(request, pk):
    stint = get_object_or_404(PostingStint, pk=pk)
    if request.method == "POST":
        from .models import leaves_left_uncovered

        emp = stint.employee
        emp_id = emp.pk
        stranded = leaves_left_uncovered(emp_id, stint.posting_date, stint.transfer_date, exclude_stint=stint.pk)
        if stranded:
            a = stranded[0]
            messages.error(request, f"Yeh posting delete nahi ho sakti: is ke dauran {a.leave_type.code} chhutti "
                                    f"{a.start_date:%d-%m-%Y} se {a.end_date:%d-%m-%Y} tak darj hai. Pehle chhutti "
                                    "cancel karein.")
            return redirect("employee_detail", pk=emp_id)
        stint.delete()
        messages.success(request, "Posting record delete kar diya gaya.")
        _sync_login(request, emp)
        return redirect("employee_detail", pk=emp_id)
    return redirect("employee_detail", pk=stint.employee_id)
