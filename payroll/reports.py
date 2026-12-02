"""Payroll reports (visible only to users with the 'payroll' permission)."""
from calendar import month_abbr
from collections import defaultdict
from datetime import date

from django import forms
from django.db.models import Count, Q, Sum
from django.urls import reverse
from django.utils import timezone

from employees.models import Employee
from reports.registry import Result, badge, link, register_filter, report

from . import services
from .models import PayrollRun, Payslip, PayslipLine

PAY = "Payroll"

register_filter("month", lambda: forms.TypedChoiceField(
    label="Month", required=False, coerce=int, empty_value=None,
    choices=[("", "Mojooda mahina")] + [(i, date(2000, i, 1).strftime("%B")) for i in range(1, 13)]))


def _month(f):
    today = timezone.localdate()
    return date(int(f.get("year") or today.year), int(f.get("month") or today.month), 1)


def _run(f):
    m = _month(f)
    return m, PayrollRun.objects.filter(month=m).first()


def _no_run(m):
    return Result(["Note"], [[f"{m:%B %Y} ka payroll abhi nahi bana. Payroll → mahina chun kar banayein."]],
                  subtitle=f"{m:%B %Y}")


def _status(run):
    return "Finalized" if run.is_final else "DRAFT (abhi final nahi)"


def slip_link(s):
    return link(s.employee.name, reverse("payslip_detail", args=[s.pk]))


@report("pay_sheet", "Salary Sheet (summary)", PAY, filters=["year", "month", "rank"], icon="wallet", order=10,
        module="payroll", action="payroll",
        description="Mahine ki tankhwah: har employee ka basic, gross, katauti aur net.")
def pay_sheet(request, f):
    m, run = _run(f)
    if not run:
        return _no_run(m)
    qs = run.payslips.select_related("employee__rank")
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    rows, tot = [], defaultdict(int)
    for i, s in enumerate(qs, 1):
        rows.append([i, s.employee.belt_no, s.rank_name, s.bps or "", slip_link(s), float(s.payable_days),
                     s.basic_pay, s.gross, s.total_deductions, s.net])
        for k in ("gross", "total_deductions", "net"):
            tot[k] += getattr(s, k)
    return Result(["#", "Belt No", "Rank", "BPS", "Name", "Payable days", "Basic (scale)", "Gross", "Deductions",
                   "Net"], rows, numeric_cols=(5, 6, 7, 8, 9), subtitle=f"{m:%B %Y} · {_status(run)}",
                  total_row=["", "", "", "", "TOTAL", "", "", tot["gross"], tot["total_deductions"], tot["net"]],
                  summary=[("Payslips", len(rows)), ("Gross", f"Rs {tot['gross']:,}"),
                           ("Net", f"Rs {tot['net']:,}")])


@report("pay_bank", "Bank Advice", PAY, filters=["year", "month"], icon="building", order=20, module="payroll",
        action="payroll", description="Bank ko bhejne ke liye: naam, CNIC, bank, account aur net tankhwah.")
def pay_bank(request, f):
    m, run = _run(f)
    if not run:
        return _no_run(m)
    rows, total, cash, cash_n = [], 0, 0, 0
    for s in run.payslips.select_related("employee__rank").order_by("bank_name", "employee__name"):
        if s.payment_mode != "bank":
            cash += s.net
            cash_n += 1
            continue
        rows.append([len(rows) + 1, s.employee.name, s.employee.cnic, s.rank_name, s.bank_name, s.account_no,
                     s.net])
        total += s.net
    return Result(["#", "Name", "CNIC", "Rank", "Bank", "Account / IBAN", "Net (Rs)"], rows, numeric_cols=(6,),
                  subtitle=f"{m:%B %Y} · {_status(run)}", total_row=["", "TOTAL", "", "", "", "", total],
                  summary=[("Bank payments", len(rows)), ("Bank total", f"Rs {total:,}"),
                           ("Cash payments", f"{cash_n} · Rs {cash:,}")])


@report("pay_heads", "Head-wise Summary", PAY, filters=["year", "month"], icon="list", order=30, module="payroll",
        action="payroll", description="Har allowance aur deduction ki kul raqam aur employees ki ginti.")
def pay_heads(request, f):
    m, run = _run(f)
    if not run:
        return _no_run(m)
    agg = (PayslipLine.objects.filter(payslip__run=run).values("kind", "code", "name")
           .annotate(total=Sum("amount"), n=Count("payslip", distinct=True)).order_by("kind", "code"))
    rows = []
    sums = defaultdict(int)
    for a in agg:
        kind = badge("Allowance", "good") if a["kind"] == "allowance" else badge("Deduction", "warning")
        rows.append([a["code"], a["name"], kind, a["n"], a["total"]])
        sums[a["kind"]] += a["total"]
    return Result(["Code", "Head", "Qisam", "Employees", "Total (Rs)"], rows, numeric_cols=(3, 4),
                  subtitle=f"{m:%B %Y} · {_status(run)}",
                  summary=[("Allowances", f"Rs {sums['allowance']:,}"), ("Deductions", f"Rs {sums['deduction']:,}"),
                           ("Net", f"Rs {sums['allowance'] - sums['deduction']:,}")])


@report("pay_annual", "Annual Salary Register", PAY, filters=["year", "rank"], icon="calendar", order=40,
        module="payroll", action="payroll",
        description="Saal bhar: har employee ki har mahine ki net tankhwah aur saal ka total (sirf finalized).")
def pay_annual(request, f):
    year = int(f.get("year") or timezone.localdate().year)
    qs = (Payslip.objects.filter(run__month__year=year, run__status="final").select_related("employee__rank", "run"))
    if f.get("rank"):
        qs = qs.filter(employee__rank=f["rank"])
    data = defaultdict(lambda: [0] * 12)
    gross = defaultdict(int)
    emps = {}
    for s in qs:
        data[s.employee_id][s.run.month.month - 1] += s.net
        gross[s.employee_id] += s.gross
        emps[s.employee_id] = s.employee
    rows = []
    col_tot = [0] * 12
    for i, (eid, e) in enumerate(sorted(emps.items(), key=lambda x: (x[1].rank.order, x[1].name)), 1):
        vals = data[eid]
        col_tot = [a + b for a, b in zip(col_tot, vals)]
        rows.append([i, link(e.name, reverse("employee_detail", args=[e.pk])), e.rank.short_name or e.rank.name]
                    + vals + [gross[eid], sum(vals)])
    cols = ["#", "Name", "Rank"] + [month_abbr[i] for i in range(1, 13)] + ["Gross (saal)", "Net (saal)"]
    return Result(cols, rows, numeric_cols=tuple(range(3, 17)), subtitle=str(year),
                  total_row=["", "TOTAL", ""] + col_tot + [sum(gross.values()), sum(col_tot)],
                  note="Har mahine ki net tankhwah. Sirf finalized payroll shamil hai.")


@report("pay_compare", "Month-to-Month Change", PAY, filters=["year", "month"], icon="repeat", order=50,
        module="payroll", action="payroll",
        description="Is mahine aur pichle mahine ki net tankhwah ka farq: payroll check karne ke liye.")
def pay_compare(request, f):
    m, run = _run(f)
    if not run:
        return _no_run(m)
    prev_m = services.previous_month(m)
    prev = {s.employee_id: s for s in Payslip.objects.filter(run__month=prev_m).select_related("employee")}
    cur = {s.employee_id: s for s in run.payslips.select_related("employee__rank")}
    rows = []
    for eid in set(prev) | set(cur):
        a, b = prev.get(eid), cur.get(eid)
        old, new = (a.net if a else 0), (b.net if b else 0)
        if old == new:
            continue
        e = (b or a).employee
        why = "Naya" if not a else ("Payroll se bahar" if not b else "")
        rows.append([link(e.name, reverse("employee_detail", args=[e.pk])), (b or a).rank_name, old, new, new - old,
                     badge(why, "primary") if why else ""])
    rows.sort(key=lambda r: -abs(r[4]))
    return Result(["Name", "Rank", f"{prev_m:%b %Y}", f"{m:%b %Y}", "Farq", ""], rows, numeric_cols=(2, 3, 4),
                  subtitle=f"{prev_m:%B %Y} → {m:%B %Y}",
                  summary=[("Tabdeeli wale employees", len(rows)),
                           ("Kul farq", f"Rs {sum(r[4] for r in rows):,}")])


@report("pay_missing", "Adhoore Pay Profiles", PAY, filters=[], icon="alert", order=60, module="payroll",
        action="payroll", description="Posted employees jin ka pay profile, basic pay ya bank account mojood nahi.")
def pay_missing(request, f):
    rows = []
    for e in Employee.objects.posted().filter(service_status="active").select_related("rank", "pay").order_by(
            "rank__order", "name"):
        try:
            pay = e.pay
        except Exception:
            pay = None
        issues = []
        if pay is None:
            issues.append("Pay profile nahi")
        else:
            if not pay.on_payroll:
                continue
            if not pay.basic_pay:
                issues.append("Basic pay nahi")
            if pay.payment_mode == "bank" and not pay.account_no:
                issues.append("Account no. nahi")
        if issues:
            rows.append([len(rows) + 1, e.belt_no, e.rank.short_name or e.rank.name,
                         link(e.name, reverse("pay_profile_edit", args=[e.pk])), e.effective_bps or "",
                         ", ".join(issues)])
    return Result(["#", "Belt No", "Rank", "Name", "BPS", "Kami"], rows, summary=[("Adhoore", len(rows))])
