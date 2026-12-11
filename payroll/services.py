"""Payroll calculation: payable days, payslip lines, runs and annual increment."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.apps import apps
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from employees.models import Employee, PostingStint

from .models import (EmployeePay, PayHead, PayrollRun, PayScale, PaySetting, Payslip, PayslipLine, rupees)


def month_bounds(d: date):
    start = d.replace(day=1)
    return start, start.replace(day=monthrange(start.year, start.month)[1])


def _overlap(a1, b1, a2, b2) -> int:
    a, b = max(a1, a2), min(b1, b2)
    return (b - a).days + 1 if b >= a else 0


def posted_ranges(emp, start, end):
    out = []
    for s in emp.stints.filter(posting_date__lte=end).filter(Q(transfer_date__isnull=True) | Q(transfer_date__gte=start)):
        a = max(s.posting_date, start)
        # the transfer (departure) date is counted as the last paid day
        b = min(s.transfer_date or end, end)
        if b >= a:
            out.append((a, b))
    return out


def unpaid_leave_days(emp, ranges, codes) -> Decimal:
    if not codes or not apps.is_installed("leaves"):
        return Decimal(0)
    from leaves.models import LeaveApplication

    total = Decimal(0)
    for a, b in ranges:
        for lv in LeaveApplication.objects.filter(employee=emp, status="approved", leave_type__code__in=codes,
                                                  start_date__lte=b, end_date__gte=a):
            if lv.half_day:
                total += Decimal("0.5") if a <= lv.start_date <= b else 0
            else:
                total += _overlap(lv.start_date, lv.end_date, a, b)
    return total


def absent_days(emp, ranges) -> int:
    if not apps.is_installed("attendance"):
        return 0
    from attendance.models import AttendanceRecord

    q = Q()
    for a, b in ranges:
        q |= Q(date__range=(a, b))
    if not ranges:
        return 0
    days = set(AttendanceRecord.objects.filter(q, employee=emp, status="A").values_list("date", flat=True))
    if days and apps.is_installed("leaves"):
        # A day under approved leave is not also cut as absent (it is paid or cut once, by the leave rules).
        from leaves.models import LeaveApplication

        for lv in LeaveApplication.objects.filter(employee=emp, status="approved", start_date__lte=max(days),
                                                  end_date__gte=min(days)):
            days = {d for d in days if not lv.start_date <= d <= lv.end_date}
    return len(days)


def eligible_employees(start, end):
    return (Employee.objects.posted_between(start, end).filter(pay__on_payroll=True)
            .select_related("rank", "pay").order_by("rank__order", "name"))


def missing_profiles(start, end):
    """Employees posted in the month who have no pay profile (or zero basic pay)."""
    return (Employee.objects.posted_between(start, end).filter(service_status="active")
            .filter(Q(pay__isnull=True) | Q(pay__on_payroll=True, pay__basic_pay=0))
            .select_related("rank").order_by("rank__order", "name"))


def compute_lines(emp, pay, factor: Decimal, heads):
    """[(head, code, name, kind, amount)] for one employee."""
    bps = emp.effective_bps
    basic = pay.basic_pay
    lines = [(None, PayslipLine.BASIC, "Basic Pay", PayHead.Kind.ALLOWANCE, rupees(basic * factor))]
    if pay.personal_pay:
        lines.append((None, PayslipLine.PERSONAL, "Personal Pay", PayHead.Kind.ALLOWANCE,
                      rupees(pay.personal_pay * factor)))
    overrides = {o.head_id: o for o in pay.overrides.all()}
    for h in heads:
        o = overrides.get(h.pk)
        if o and o.excluded:
            continue
        if o and o.amount is not None:
            amount = o.amount
        else:
            if not h.applies_to_bps(bps):
                continue
            amount = h.default_amount(basic)
        if h.prorate:
            amount = rupees(amount * factor)
        if amount:
            lines.append((h, h.code, h.name, h.kind, amount))
    return lines


@transaction.atomic
def generate(run: PayrollRun):
    """(Re)build every payslip of a draft run. Manual lines (arrears, recoveries) are kept."""
    if run.is_final:
        raise ValueError("Finalized payroll dobara generate nahi ho sakta.")
    start, end = month_bounds(run.month)
    dim = end.day
    setting = PaySetting.get()
    codes = setting.unpaid_codes
    heads = list(PayHead.objects.filter(is_active=True))
    emps = list(eligible_employees(start, end))
    keep_ids = {e.pk for e in emps}
    run.payslips.exclude(employee_id__in=keep_ids).delete()
    existing = {p.employee_id: p for p in run.payslips.all()}
    for emp in emps:
        pay = emp.pay
        ranges = posted_ranges(emp, start, end)
        posted = sum((b - a).days + 1 for a, b in ranges)
        lwp = unpaid_leave_days(emp, ranges, codes)
        absent = absent_days(emp, ranges) if setting.deduct_absent else 0
        payable = max(Decimal(posted) - lwp - absent, Decimal(0))
        factor = payable / dim
        slip = existing.get(emp.pk) or Payslip(run=run, employee=emp)
        slip.rank_name = emp.rank.short_name or emp.rank.name
        slip.bps = emp.effective_bps
        slip.basic_pay = pay.basic_pay
        slip.days_in_month = dim
        slip.posted_days = posted
        slip.unpaid_leave_days = lwp
        slip.absent_days = absent
        slip.payable_days = payable
        slip.payment_mode = pay.payment_mode
        slip.bank_name = pay.bank_name
        slip.account_no = pay.account_no
        slip.save()
        slip.lines.filter(manual=False).delete()
        PayslipLine.objects.bulk_create([
            PayslipLine(payslip=slip, head=h, code=code, name=name, kind=kind, amount=amt, order=i)
            for i, (h, code, name, kind, amt) in enumerate(compute_lines(emp, pay, factor, heads))])
        slip.recompute()
    return len(emps)


def finalize(run, user):
    run.status = PayrollRun.Status.FINAL
    run.finalized_at = timezone.now()
    run.finalized_by = user
    run.save()


def reopen(run):
    run.status = PayrollRun.Status.DRAFT
    run.finalized_at = None
    run.finalized_by = None
    run.save()


@transaction.atomic
def apply_increment(pays):
    """Add one annual increment (per the employee's BPS scale) to each pay profile. Returns (done, at_max, no_scale)."""
    scales = {s.bps: s for s in PayScale.objects.all()}
    done = at_max = no_scale = 0
    for pay in pays:
        scale = scales.get(pay.employee.effective_bps)
        if not scale:
            no_scale += 1
            continue
        new = scale.next_basic(pay.basic_pay)
        if new == pay.basic_pay:
            at_max += 1
            continue
        pay.basic_pay = new
        pay.save()
        done += 1
    return done, at_max, no_scale


def previous_month(d: date) -> date:
    return (d.replace(day=1) - timedelta(days=1)).replace(day=1)
