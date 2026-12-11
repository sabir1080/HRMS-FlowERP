"""Leave business rules: validation, ledger postings, credits, year opening/closing."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from core.audit import get_current_user
from employees.models import Employee, PostingStint

from .models import (ApprovalAction, ApprovalStep, LeaveApplication, LeaveEntry, LeaveType, LeaveYear, balance,
                     lapse_amount, num)

D0 = Decimal("0")


def fmt(d):
    return d.strftime("%d-%m-%Y")


def round_half(x: Decimal) -> Decimal:
    return (x * 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2


# ---------------------------------------------------------------- validation
def days_by_month(start: date, end: date, half_day=False) -> dict:
    """{(year, month): days} for a leave period (half day = 0.5)."""
    if half_day:
        return {(start.year, start.month): Decimal("0.5")}
    out = {}
    d = start
    while d <= end:
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        last = min(end, nxt - timedelta(days=1))
        out[(d.year, d.month)] = Decimal((last - d).days + 1)
        d = nxt
    return out


def check_monthly_limit(app: LeaveApplication, statuses):
    lt = app.leave_type
    mine = days_by_month(app.start_date, app.end_date, app.half_day)
    others = LeaveApplication.objects.filter(employee=app.employee, leave_type=lt, status__in=statuses,
                                             end_date__gte=date(*min(mine), 1),
                                             start_date__lte=app.end_date).exclude(pk=app.pk)
    used = {}
    for o in others:
        for k, v in days_by_month(o.start_date, o.end_date, o.half_day).items():
            used[k] = used.get(k, D0) + v
    for (y, m), d in sorted(mine.items()):
        total = used.get((y, m), D0) + d
        if total > lt.max_per_month:
            already = used.get((y, m), D0)
            raise ValidationError({"end_date": f"{lt.name} ki mahana had {num(lt.max_per_month)} din hai. "
                                               f"{date(y, m, 1):%B %Y} mein pehle se {num(already)} din li ja chuki hai, "
                                               f"is darkhwast ke {num(d)} din mila kar {num(total)} ho jayengi."})


def validate_application(app: LeaveApplication):
    if not (app.employee_id and app.leave_type_id and app.start_date and app.end_date):
        return
    lt, emp = app.leave_type, app.employee
    if app.end_date < app.start_date:
        raise ValidationError({"end_date": "'To' date 'From' se pehle nahi ho sakti."})
    if app.half_day:
        if not lt.allow_half_day:
            raise ValidationError({"half_day": f"{lt.name} mein half day ki ijazat nahi."})
        if app.start_date != app.end_date:
            raise ValidationError({"half_day": "Half day ke liye From aur To ek hi din hona chahiye."})

    year = LeaveYear.for_date(app.start_date)
    if year is None:
        raise ValidationError(f"Leave year {app.start_date.year} abhi bana nahi. Leave Years se pehle saal open karein.")
    if app.end_date > year.end_date:
        raise ValidationError({"end_date": f"Chhutti do saal par phaili hai. {fmt(year.end_date)} tak aur us ke baad "
                                           "wala hissa alag alag darj karein."})
    if not year.is_open:
        raise ValidationError(f"{year} band (closed) ho chuka hai. Is mein tabdeeli nahi ho sakti.")
    app.year = year
    app.days = app.compute_days()

    if lt.gender and emp.gender != lt.gender:
        raise ValidationError({"leave_type": f"{lt.name} sirf {lt.get_gender_display().replace('Sirf ', '')} "
                                             "employees ke liye hai."})
    if lt.max_per_application and app.days > lt.max_per_application:
        raise ValidationError({"end_date": f"{lt.name} ek dafa mein zyada se zyada {num(lt.max_per_application)} din. "
                                           f"Yeh {num(app.days)} din hain."})

    active = (LeaveApplication.Status.APPROVED, LeaveApplication.Status.PENDING)
    if app.status in active and lt.max_per_month:
        from core.features import is_enabled

        if is_enabled("leave_monthly_limit"):
            check_monthly_limit(app, active)
    if app.status in active:
        clash = LeaveApplication.objects.filter(
            employee=emp, status__in=active,
            start_date__lte=app.end_date, end_date__gte=app.start_date).exclude(pk=app.pk).first()
        if clash:
            what = "chhutti darj" if clash.status == "approved" else "chhutti ki darkhwast (pending)"
            raise ValidationError(f"In dates mein pehle se {what} hai: {clash.leave_type.code} "
                                  f"{fmt(clash.start_date)} se {fmt(clash.end_date)}.")

        covered = PostingStint.objects.filter(employee=emp, posting_date__lte=app.start_date).filter(
            Q(transfer_date__isnull=True) | Q(transfer_date__gte=app.end_date)).exists()
        if not covered:
            raise ValidationError("Yeh employee in tamam dates mein Police-15, Calling Center par posted nahi tha.")

        # Balance within this leave's own year: later years' credits don't count, and the unused part
        # of an earlier year that would lapse at closing is left out even if that year is still open.
        current = balance(emp, lt, upto=year.end_date)
        if app.pk:
            own = LeaveEntry.objects.filter(application_id=app.pk).aggregate(s=Sum("days"))["s"] or D0
            current -= own  # own entry is negative; add it back
        # Days already requested in other pending applications are reserved.
        reserved = LeaveApplication.objects.filter(
            employee=emp, leave_type=lt, status=LeaveApplication.Status.PENDING).exclude(pk=app.pk).aggregate(
            s=Sum("days"))["s"] or D0
        current -= reserved
        remaining = current - app.days
        app._balance_before = current
        app._balance_after = remaining
        if remaining < 0 and not lt.allow_negative:
            raise ValidationError({"end_date": f"{lt.name} ka balance {num(current)} din hai, {num(app.days)} din ki "
                                               "chhutti nahi di ja sakti."})


# ---------------------------------------------------------------- ledger postings
@transaction.atomic
def save_application(app: LeaveApplication):
    app.save()
    if app.status == LeaveApplication.Status.APPROVED:
        LeaveEntry.objects.update_or_create(application=app, defaults={
            "employee": app.employee, "leave_type": app.leave_type, "year": app.year, "date": app.start_date,
            "kind": LeaveEntry.Kind.AVAILED, "days": -app.days, "created_by": get_current_user(),
            "remarks": f"{fmt(app.start_date)} – {fmt(app.end_date)}" + (f" · {app.order_no}" if app.order_no else ""),
        })
    else:
        LeaveEntry.objects.filter(application=app).delete()
    return app


@transaction.atomic
def cancel_application(app: LeaveApplication, reason=""):
    if not app.year.is_open:
        raise ValidationError(f"{app.year} band ho chuka hai.")
    was_pending = app.status == LeaveApplication.Status.PENDING
    app.status = LeaveApplication.Status.CANCELLED
    app.cancel_reason = reason
    app.current_step = None
    app.save()
    LeaveEntry.objects.filter(application=app).delete()
    if was_pending:
        ApprovalAction.objects.create(application=app, action=ApprovalAction.Action.CANCEL,
                                      user=get_current_user(), remarks=reason)


# ---------------------------------------------------------------- approval workflow
def steps_for(app: LeaveApplication):
    return [s for s in ApprovalStep.objects.prefetch_related("leave_types").filter(is_active=True)
            if s.applies_to(app)]


def default_approvers():
    from accounts.models import User

    return User.objects.filter(is_active=True).filter(Q(role__in=["superadmin", "admin"]) | Q(is_superuser=True))


def can_act(user, app: LeaveApplication) -> bool:
    if app.status != LeaveApplication.Status.PENDING or not user.is_authenticated:
        return False
    if getattr(user, "employee_id", None) == app.employee_id and not user.is_super_admin:
        return False  # nobody approves their own leave
    if user.is_super_admin:
        return True
    if app.current_step_id:
        return app.current_step.approvers.filter(pk=user.pk).exists()
    return default_approvers().filter(pk=user.pk).exists()


def pending_for(user):
    """Pending applications this user can act on (approval inbox)."""
    qs = LeaveApplication.objects.filter(status=LeaveApplication.Status.PENDING).select_related(
        "employee__rank", "leave_type", "current_step", "created_by")
    if user.is_super_admin:
        return qs
    mine = qs.filter(current_step__approvers=user)
    if default_approvers().filter(pk=user.pk).exists():
        mine = mine | qs.filter(current_step__isnull=True)
    return mine.exclude(employee_id=getattr(user, "employee_id", None) or 0).distinct()


@transaction.atomic
def submit_application(app: LeaveApplication, user):
    """Save a new leave request as PENDING and send it to the first approval level."""
    app.status = LeaveApplication.Status.PENDING
    steps = steps_for(app)
    app.current_step = steps[0] if steps else None
    app.save()
    ApprovalAction.objects.create(application=app, action=ApprovalAction.Action.SUBMIT, user=user,
                                  remarks=app.reason)
    return app


@transaction.atomic
def approve(app: LeaveApplication, user, remarks=""):
    if not can_act(user, app):
        raise ValidationError("Aap is darkhwast par faisla nahi kar sakte.")
    step = app.current_step
    ApprovalAction.objects.create(application=app, step=step, step_name=step.name if step else "Admin",
                                  action=ApprovalAction.Action.APPROVE, user=user, remarks=remarks)
    steps = steps_for(app)
    nxt = None
    if step is not None and step in steps:
        idx = steps.index(step)
        nxt = steps[idx + 1] if idx + 1 < len(steps) else None
    if user.is_super_admin:
        nxt = None  # Super Admin's approval is final
    if nxt:
        app.current_step = nxt
        app.save(update_fields=["current_step", "updated_at"])
        return False
    # Final approval: re-check rules with the balance as it is now, then post to the ledger.
    app.status = LeaveApplication.Status.APPROVED
    app.current_step = None
    if not app.sanctioned_by:
        app.sanctioned_by = (user.designation or user.display_name)[:100]
    app.full_clean()
    save_application(app)
    return True


@transaction.atomic
def reject(app: LeaveApplication, user, remarks):
    if not can_act(user, app):
        raise ValidationError("Aap is darkhwast par faisla nahi kar sakte.")
    step = app.current_step
    ApprovalAction.objects.create(application=app, step=step, step_name=step.name if step else "Admin",
                                  action=ApprovalAction.Action.REJECT, user=user, remarks=remarks)
    app.status = LeaveApplication.Status.REJECTED
    app.current_step = None
    app.cancel_reason = remarks
    app.save()


def set_opening_balance(employee, leave_type, days: Decimal, year: LeaveYear):
    if days is None or days == 0:
        LeaveEntry.objects.filter(employee=employee, leave_type=leave_type, kind=LeaveEntry.Kind.OPENING).delete()
        return
    LeaveEntry.objects.update_or_create(
        employee=employee, leave_type=leave_type, kind=LeaveEntry.Kind.OPENING,
        defaults={"year": year, "date": year.start_date, "days": days, "created_by": get_current_user(),
                  "remarks": "Opening balance (service record ke mutabiq)"})


def add_adjustment(employee, leave_type, days: Decimal, on: date, remarks: str):
    year = LeaveYear.for_date(on)
    if not year or not year.is_open:
        raise ValidationError("Is date ka leave year open nahi.")
    return LeaveEntry.objects.create(employee=employee, leave_type=leave_type, year=year, date=on,
                                     kind=LeaveEntry.Kind.ADJUSTMENT, days=days, remarks=remarks,
                                     created_by=get_current_user())


# ---------------------------------------------------------------- credits
def _first_posting_in(emp_id, start, end):
    s = PostingStint.objects.filter(employee_id=emp_id, posting_date__lte=end).filter(
        Q(transfer_date__isnull=True) | Q(transfer_date__gte=start)).order_by("posting_date").first()
    return max(s.posting_date, start) if s else start


def _month_ranges(year: LeaveYear, upto: date):
    y, m = year.start_date.year, year.start_date.month
    while True:
        start = date(y, m, 1)
        if start > min(year.end_date, upto):
            break
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        yield start, min(nxt.toordinal() - 1, year.end_date.toordinal()), f"{y}-{m:02d}"
        y, m = nxt.year, nxt.month


@transaction.atomic
def run_credits(year: LeaveYear | None = None, upto: date | None = None) -> int:
    """Create any missing yearly/monthly credits. Safe to run any number of times."""
    year = year or LeaveYear.current()
    if year is None or not year.is_open:
        return 0
    upto = min(upto or timezone.localdate(), year.end_date)
    created = 0
    types = LeaveType.objects.filter(is_active=True).exclude(credit_method=LeaveType.Credit.MANUAL)
    active = Employee.objects.filter(service_status=Employee.ServiceStatus.ACTIVE)

    for lt in types:
        existing = set(LeaveEntry.objects.filter(leave_type=lt, kind=LeaveEntry.Kind.CREDIT, year=year)
                       .values_list("employee_id", "period"))
        new = []
        if lt.credit_method == LeaveType.Credit.YEARLY and lt.annual_quota > 0:
            period = str(year.year)
            emps = active.posted_between(year.start_date, upto)
            if lt.gender:
                emps = emps.filter(gender=lt.gender)
            for emp_id in emps.values_list("pk", flat=True):
                if (emp_id, period) in existing:
                    continue
                on = _first_posting_in(emp_id, year.start_date, upto)
                days = lt.annual_quota
                if lt.prorate_yearly and on > year.start_date:
                    months_left = 12 - on.month + 1
                    days = round_half(lt.annual_quota * months_left / 12)
                new.append(LeaveEntry(employee_id=emp_id, leave_type=lt, year=year, date=on,
                                      kind=LeaveEntry.Kind.CREDIT, days=days, period=period,
                                      remarks=f"Saalana quota {year.year}"))
        elif lt.credit_method == LeaveType.Credit.MONTHLY and lt.monthly_rate > 0:
            for m_start, m_end_ord, period in _month_ranges(year, upto):
                m_end = date.fromordinal(m_end_ord)
                emps = active.posted_between(m_start, m_end)
                if lt.gender:
                    emps = emps.filter(gender=lt.gender)
                for emp_id in emps.values_list("pk", flat=True):
                    if (emp_id, period) in existing:
                        continue
                    new.append(LeaveEntry(employee_id=emp_id, leave_type=lt, year=year, date=m_start,
                                          kind=LeaveEntry.Kind.CREDIT, days=lt.monthly_rate, period=period,
                                          remarks=f"Mahana credit {period}"))
        LeaveEntry.objects.bulk_create(new)
        created += len(new)
    return created


# ---------------------------------------------------------------- years
def ensure_year(y: int) -> LeaveYear:
    obj, _ = LeaveYear.objects.get_or_create(year=y, defaults={"start_date": date(y, 1, 1),
                                                              "end_date": date(y, 12, 31)})
    return obj


def closing_preview(year: LeaveYear):
    """Rows of what year-end closing will do, per employee & leave type."""
    rows = []
    sums = (LeaveEntry.objects.filter(date__lte=year.end_date)
            .values("employee", "leave_type").annotate(bal=Sum("days")))
    types = {t.pk: t for t in LeaveType.objects.all()}
    emps = {e.pk: e for e in Employee.objects.select_related("rank").filter(
        pk__in={s["employee"] for s in sums})}
    for s in sums:
        lt, bal = types[s["leave_type"]], s["bal"] or D0
        lapse = lapse_amount(lt, bal)
        rows.append({"employee": emps[s["employee"]], "leave_type": lt, "balance": bal, "lapse": lapse,
                     "carry": bal - lapse})
    rows.sort(key=lambda r: (r["employee"].rank.order, r["employee"].name, r["leave_type"].order))
    return rows


@transaction.atomic
def close_year(year: LeaveYear, user):
    if not year.is_open:
        raise ValidationError("Yeh saal pehle se band hai.")
    if timezone.localdate() <= year.end_date:
        raise ValidationError(f"{year} abhi khatam nahi hua ({fmt(year.end_date)}).")
    waiting = year.applications.filter(status=LeaveApplication.Status.PENDING).count()
    if waiting:
        raise ValidationError(f"{year} ki {waiting} chhutti ki darkhwast(ein) abhi approval ke intezar mein hain. "
                              "Saal band karne se pehle Leave Approvals mein un ka faisla karein (approve, reject "
                              "ya cancel). Band saal mein un par faisla nahi ho sakega.")
    run_credits(year, upto=year.end_date)
    lapses = 0
    for r in closing_preview(year):
        if r["lapse"] > 0:
            LeaveEntry.objects.create(employee=r["employee"], leave_type=r["leave_type"], year=year,
                                      date=year.end_date, kind=LeaveEntry.Kind.LAPSE, days=-r["lapse"],
                                      remarks=f"Year-end closing {year.year}", created_by=user)
            lapses += 1
    year.status = LeaveYear.Status.CLOSED
    year.closed_at = timezone.now()
    year.closed_by = user
    year.save()
    nxt = ensure_year(year.year + 1)
    run_credits(nxt)
    return lapses, nxt
