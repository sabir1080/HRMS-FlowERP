"""
Payroll: pay scales (BPS), pay heads (allowances / deductions), employee pay
profiles, monthly payroll runs and payslips.

All money is kept in whole rupees (PositiveIntegerField / IntegerField), the way
government pay bills are prepared.
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import models

from core.models import TimeStampedModel
from employees.models import Employee


def rupees(x) -> int:
    return int(Decimal(x).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class PayScale(models.Model):
    """Basic Pay Scale: minimum, annual increment and maximum (from the latest Govt notification)."""

    bps = models.PositiveSmallIntegerField("BPS", unique=True)
    minimum = models.PositiveIntegerField("Minimum (Rs)")
    increment = models.PositiveIntegerField("Annual increment (Rs)")
    maximum = models.PositiveIntegerField("Maximum (Rs)")
    stages = models.PositiveSmallIntegerField("Stages", default=30, help_text="Kitne increments tak scale chalta hai.")

    class Meta:
        ordering = ["bps"]

    def __str__(self):
        return f"BPS-{self.bps}: {self.minimum:,}-{self.increment:,}-{self.maximum:,}"

    def clean(self):
        if self.minimum is not None and self.maximum is not None and self.maximum < self.minimum:
            raise ValidationError({"maximum": "Maximum, minimum se kam nahi ho sakta."})

    def stage_of(self, basic: int):
        if not basic or not self.increment or basic < self.minimum:
            return None
        return (basic - self.minimum) // self.increment

    def next_basic(self, basic: int) -> int:
        """One annual increment, capped at the maximum of the scale."""
        if not basic:
            return self.minimum
        return min(basic + self.increment, max(self.maximum, basic))


class PayHead(models.Model):
    class Kind(models.TextChoices):
        ALLOWANCE = "allowance", "Allowance (aamdani)"
        DEDUCTION = "deduction", "Deduction (katauti)"

    class Calc(models.TextChoices):
        FIXED = "fixed", "Muqarrar raqam (Rs)"
        PERCENT = "percent", "Basic pay ka %"
        MANUAL = "manual", "Sirf employee-wise (har employee ki apni raqam)"

    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=12, unique=True, help_text="Short code, maslan HRA, GPF")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    calc = models.CharField("Hisaab", max_length=10, choices=Calc.choices, default=Calc.FIXED)
    value = models.DecimalField("Raqam / %", max_digits=10, decimal_places=2, default=0,
                                help_text="Fixed ke liye rupees, % ke liye percent (maslan 45).")
    bps_from = models.PositiveSmallIntegerField("BPS se", null=True, blank=True,
                                                help_text="Khali = har BPS. Maslan sirf BPS 1-15 ke liye.")
    bps_to = models.PositiveSmallIntegerField("BPS tak", null=True, blank=True)
    prorate = models.BooleanField("Kam dinon par hissa-wari", default=True,
                                  help_text="On = mahine mein kam payable din hon to raqam usi hisaab se kam hogi.")
    order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["kind", "order", "name"]

    def __str__(self):
        return f"{self.code} - {self.name}"

    def clean(self):
        if self.bps_from and self.bps_to and self.bps_from > self.bps_to:
            raise ValidationError({"bps_to": "'BPS tak' 'BPS se' se kam nahi ho sakta."})
        if self.calc == self.Calc.PERCENT and self.value and self.value > 100:
            raise ValidationError({"value": "Percent 100 se zyada nahi ho sakta."})

    def applies_to_bps(self, bps) -> bool:
        if bps is None:
            return not (self.bps_from or self.bps_to)
        if self.bps_from and bps < self.bps_from:
            return False
        if self.bps_to and bps > self.bps_to:
            return False
        return True

    def default_amount(self, basic: int) -> int:
        if self.calc == self.Calc.PERCENT:
            return rupees(Decimal(basic or 0) * self.value / 100)
        if self.calc == self.Calc.FIXED:
            return rupees(self.value)
        return 0

    @property
    def rule_text(self):
        v = self.value.normalize() if self.value is not None else 0
        txt = {"fixed": f"Rs {rupees(self.value):,}", "percent": f"{v}% of basic",
               "manual": "Employee-wise"}[self.calc]
        if self.bps_from or self.bps_to:
            txt += f" · BPS {self.bps_from or 1}-{self.bps_to or 22}"
        return txt


class PaySetting(models.Model):
    """Single row of payroll rules."""

    deduct_absent = models.BooleanField(
        "Ghair-haazri par tankhwah katein", default=False,
        help_text="On = Attendance mein 'Absent' din payable dinon se nikal diye jayenge.")
    unpaid_leave_codes = models.CharField(
        "Bila tankhwah chhutti (codes)", max_length=100, blank=True, default="LWP, EOL",
        help_text="Leave type codes, comma se alag. In chhuttiyon ke din tankhwah nahi milti.")
    payslip_note = models.CharField("Payslip ke neeche note", max_length=200, blank=True,
                                    default="Yeh computer se bani payslip hai.")

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def unpaid_codes(self):
        return [c.strip().upper() for c in (self.unpaid_leave_codes or "").split(",") if c.strip()]


class EmployeePay(TimeStampedModel):
    """Pay profile of one employee."""

    class Mode(models.TextChoices):
        BANK = "bank", "Bank account"
        CASH = "cash", "Cash / cheque"

    employee = models.OneToOneField(Employee, on_delete=models.CASCADE, related_name="pay")
    basic_pay = models.PositiveIntegerField("Basic pay (Rs)", default=0)
    on_payroll = models.BooleanField("Payroll mein shamil", default=True,
                                     help_text="Off = is employee ki tankhwah yahan se nahi banti (maslan doosra office).")
    payment_mode = models.CharField(max_length=5, choices=Mode.choices, default=Mode.BANK)
    bank_name = models.CharField(max_length=80, blank=True)
    branch = models.CharField("Branch / code", max_length=80, blank=True)
    account_no = models.CharField("Account no. / IBAN", max_length=34, blank=True)
    gpf_no = models.CharField("GP Fund no.", max_length=30, blank=True)
    ntn = models.CharField("NTN", max_length=20, blank=True)
    personal_pay = models.PositiveIntegerField("Personal pay (Rs)", default=0, blank=True,
                                               help_text="Scale ke maximum ke baad milne wala personal pay, agar ho.")
    remarks = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "employee pay profile"

    def __str__(self):
        return f"Pay: {self.employee.name}"

    def clean(self):
        if self.on_payroll and self.payment_mode == self.Mode.BANK and not self.account_no:
            raise ValidationError({"account_no": "Bank se adaigi ke liye account no. zaroori hai."})


class EmployeePayHead(models.Model):
    """Employee-wise override of a pay head: a fixed amount, or excluded."""

    pay = models.ForeignKey(EmployeePay, on_delete=models.CASCADE, related_name="overrides")
    head = models.ForeignKey(PayHead, on_delete=models.CASCADE, related_name="overrides")
    amount = models.PositiveIntegerField(null=True, blank=True, help_text="Khali = head ka default.")
    excluded = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pay", "head"], name="one_override_per_head")]


class PayrollRun(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        FINAL = "final", "Finalized"

    month = models.DateField(unique=True, help_text="Mahine ki pehli tareekh")
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.DRAFT)
    finalized_at = models.DateTimeField(null=True, blank=True)
    finalized_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    remarks = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-month"]

    def __str__(self):
        return f"Payroll {self.month:%B %Y}"

    @property
    def is_final(self):
        return self.status == self.Status.FINAL

    def totals(self):
        agg = self.payslips.aggregate(g=models.Sum("gross"), d=models.Sum("total_deductions"), n=models.Sum("net"),
                                      c=models.Count("id"))
        return {"gross": agg["g"] or 0, "deductions": agg["d"] or 0, "net": agg["n"] or 0, "count": agg["c"]}


class Payslip(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="payslips")
    # snapshot at the time of generation
    rank_name = models.CharField(max_length=60, blank=True)
    bps = models.PositiveSmallIntegerField(null=True, blank=True)
    basic_pay = models.PositiveIntegerField(default=0)
    days_in_month = models.PositiveSmallIntegerField(default=30)
    posted_days = models.PositiveSmallIntegerField(default=0)
    unpaid_leave_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    absent_days = models.PositiveSmallIntegerField(default=0)
    payable_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    gross = models.IntegerField(default=0)
    total_deductions = models.IntegerField(default=0)
    net = models.IntegerField(default=0)
    payment_mode = models.CharField(max_length=5, blank=True)
    bank_name = models.CharField(max_length=80, blank=True)
    account_no = models.CharField(max_length=34, blank=True)

    class Meta:
        ordering = ["employee__rank__order", "employee__name"]
        constraints = [models.UniqueConstraint(fields=["run", "employee"], name="one_payslip_per_month")]

    def __str__(self):
        return f"{self.employee.name} {self.run.month:%m-%Y}"

    @property
    def allowances(self):
        return [ln for ln in self.lines.all() if ln.kind == PayHead.Kind.ALLOWANCE]

    @property
    def deductions(self):
        return [ln for ln in self.lines.all() if ln.kind == PayHead.Kind.DEDUCTION]

    def recompute(self):
        lines = list(self.lines.all())
        self.gross = sum(ln.amount for ln in lines if ln.kind == PayHead.Kind.ALLOWANCE)
        self.total_deductions = sum(ln.amount for ln in lines if ln.kind == PayHead.Kind.DEDUCTION)
        self.net = self.gross - self.total_deductions
        self.save(update_fields=["gross", "total_deductions", "net"])


class PayslipLine(models.Model):
    BASIC = "BASIC"
    PERSONAL = "PP"

    payslip = models.ForeignKey(Payslip, on_delete=models.CASCADE, related_name="lines")
    head = models.ForeignKey(PayHead, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    code = models.CharField(max_length=12)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=PayHead.Kind.choices)
    amount = models.IntegerField(default=0)
    manual = models.BooleanField(default=False, help_text="Haath se dala gaya (arrears, recovery waghaira). "
                                                         "Dobara generate karne par mehfooz rehta hai.")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["kind", "order", "id"]


def month_start(d: date) -> date:
    return d.replace(day=1)
