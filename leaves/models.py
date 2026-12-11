from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from core.models import TimeStampedModel
from employees.models import Employee


def num(x) -> str:
    """20.0 -> '20', 0.5 -> '0.5'"""
    if x is None:
        return ""
    x = Decimal(x)
    return str(int(x)) if x == x.to_integral_value() else str(x.normalize())


class LeaveType(models.Model):
    class Credit(models.TextChoices):
        YEARLY = "yearly", "Saalana (1 January ko poora quota)"
        MONTHLY = "monthly", "Mahana (har mahine ki duty par)"
        MANUAL = "manual", "Sirf manual (opening / adjustment)"

    class Gender(models.TextChoices):
        ANY = "", "Sab ke liye"
        MALE = "M", "Sirf male"
        FEMALE = "F", "Sirf female"

    name = models.CharField(max_length=60, unique=True)
    code = models.CharField(max_length=10, unique=True)
    description = models.CharField(max_length=255, blank=True)
    color = models.CharField(max_length=7, default="#2563eb")

    credit_method = models.CharField(max_length=10, choices=Credit.choices, default=Credit.YEARLY)
    annual_quota = models.DecimalField("Saalana quota (din)", max_digits=6, decimal_places=1, default=0,
                                       help_text="Yearly credit ke liye.")
    monthly_rate = models.DecimalField("Mahana credit (din)", max_digits=5, decimal_places=1, default=0,
                                       help_text="Monthly credit ke liye, maslan EL = 4 din har mahina.")
    prorate_yearly = models.BooleanField("Saal ke beech aane walon ko hissa-wari quota", default=False,
                                         help_text="On ho to saal ke beech posting par baqi mahinon ke hisaab se quota milega.")

    carry_forward = models.BooleanField("Agle saal carry forward", default=False,
                                        help_text="Off ho to saal khatam hone par bacha balance lapse ho jayega.")
    max_carry_forward = models.DecimalField("Zyada se zyada carry forward", max_digits=6, decimal_places=1,
                                            null=True, blank=True, help_text="Khali = koi had nahi.")
    max_per_application = models.DecimalField("Ek dafa mein zyada se zyada", max_digits=6, decimal_places=1,
                                              null=True, blank=True, help_text="Khali = koi had nahi.")
    max_per_month = models.DecimalField("Ek mahine mein zyada se zyada", max_digits=5, decimal_places=1,
                                        null=True, blank=True,
                                        help_text="Optional. Khali = koi mahana had nahi. Maslan CL ke liye 4.")
    allow_negative = models.BooleanField("Balance se zyada chhutti ki ijazat", default=False,
                                         help_text="Off = balance khatam ho to entry nahi hogi. On = sirf warning.")
    allow_half_day = models.BooleanField("Aadha din (half day) ki ijazat", default=False)
    requires_certificate = models.BooleanField("Certificate zaroori (maslan medical)", default=False)
    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True, default="")
    order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def rule_summary(self):
        parts = []
        if self.credit_method == self.Credit.YEARLY:
            parts.append(f"{num(self.annual_quota)} din/saal")
        elif self.credit_method == self.Credit.MONTHLY:
            parts.append(f"{num(self.monthly_rate)} din/mahina")
        else:
            parts.append("Manual")
        parts.append("Carry forward" + (f" (max {num(self.max_carry_forward)})" if self.max_carry_forward else "")
                     if self.carry_forward else "Lapse")
        if self.max_per_application:
            parts.append(f"max {num(self.max_per_application)}/dafa")
        if self.max_per_month:
            parts.append(f"max {num(self.max_per_month)}/mahina")
        if self.requires_certificate:
            parts.append("Certificate")
        return " · ".join(parts)


class LeaveYear(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    year = models.PositiveSmallIntegerField(unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-year"]

    def __str__(self):
        return f"Leave Year {self.year}"

    @property
    def is_open(self):
        return self.status == self.Status.OPEN

    @classmethod
    def for_date(cls, d: date):
        return cls.objects.filter(start_date__lte=d, end_date__gte=d).first()

    @classmethod
    def current(cls):
        from django.utils import timezone

        return cls.for_date(timezone.localdate())


class LeaveApplication(TimeStampedModel):
    """A sanctioned leave, recorded with its order number."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leaves")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="applications")
    year = models.ForeignKey(LeaveYear, on_delete=models.PROTECT, related_name="applications", editable=False)
    start_date = models.DateField("From")
    end_date = models.DateField("To")
    half_day = models.BooleanField("Half day", default=False)
    days = models.DecimalField(max_digits=6, decimal_places=1, editable=False)
    reason = models.CharField("Reason / Purpose", max_length=200, blank=True)
    order_no = models.CharField("Sanction order no.", max_length=60, blank=True)
    order_date = models.DateField("Order date", null=True, blank=True)
    sanctioned_by = models.CharField("Sanctioning authority", max_length=100, blank=True,
                                     help_text="Maslan: SP Police-15, Calling Center")
    address_during_leave = models.CharField("Chhutti ke dauran pata / rabta", max_length=200, blank=True)
    certificate = models.FileField("Certificate / document", upload_to="leaves/certificates/", blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED)
    current_step = models.ForeignKey("ApprovalStep", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+", editable=False)
    cancel_reason = models.CharField(max_length=200, blank=True)
    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "leave record"

    @property
    def is_active_request(self):
        return self.status in (self.Status.PENDING, self.Status.APPROVED)

    @property
    def status_tone(self):
        return {"approved": "good", "pending": "warning", "rejected": "critical"}.get(self.status, "neutral")

    def __str__(self):
        return f"{self.employee.name}: {self.leave_type.code} {self.start_date:%d-%m-%Y}–{self.end_date:%d-%m-%Y}"

    @property
    def certificate_missing(self):
        return self.leave_type.requires_certificate and not self.certificate

    def compute_days(self) -> Decimal:
        if self.half_day:
            return Decimal("0.5")
        return Decimal((self.end_date - self.start_date).days + 1)

    def clean(self):
        from .services import validate_application

        validate_application(self)


class ApprovalStep(models.Model):
    """One level in the leave approval chain, e.g. 1. In-charge  2. DSP  3. SP (only for > 15 days)."""

    order = models.PositiveSmallIntegerField(default=1, help_text="Pehle kaunsa level (1, 2, 3…)")
    name = models.CharField("Level ka naam", max_length=60, help_text="Maslan: Shift In-charge, DSP, SP")
    approvers = models.ManyToManyField("accounts.User", related_name="approval_steps",
                                       help_text="Yeh users is level par approve/reject kar sakte hain.")
    min_days = models.DecimalField("Sirf jab chhutti itne din ya zyada ho", max_digits=5, decimal_places=1,
                                   default=0, help_text="0 = har chhutti is level se guzregi. Maslan 15 = sirf lambi chhutti.")
    leave_types = models.ManyToManyField(LeaveType, blank=True, related_name="approval_steps",
                                         help_text="Khali = tamam leave types.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.order}. {self.name}"

    def applies_to(self, app) -> bool:
        if not self.is_active or app.days < self.min_days:
            return False
        type_ids = [t.pk for t in self.leave_types.all()]
        return not type_ids or app.leave_type_id in type_ids


class ApprovalAction(models.Model):
    class Action(models.TextChoices):
        SUBMIT = "submit", "Apply kiya"
        APPROVE = "approve", "Approve"
        REJECT = "reject", "Reject"
        CANCEL = "cancel", "Cancel"

    application = models.ForeignKey(LeaveApplication, on_delete=models.CASCADE, related_name="actions")
    step = models.ForeignKey(ApprovalStep, null=True, blank=True, on_delete=models.SET_NULL)
    step_name = models.CharField(max_length=60, blank=True)
    action = models.CharField(max_length=10, choices=Action.choices)
    user = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    remarks = models.CharField(max_length=255, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]


class LeaveEntry(models.Model):
    """Ledger: every change in a leave balance. Balance = sum of days."""

    class Kind(models.TextChoices):
        OPENING = "opening", "Opening balance"
        CREDIT = "credit", "Credit"
        AVAILED = "availed", "Leave availed"
        LAPSE = "lapse", "Lapsed (year end)"
        ADJUSTMENT = "adjustment", "Adjustment"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_entries")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="entries")
    year = models.ForeignKey(LeaveYear, on_delete=models.PROTECT, related_name="entries")
    date = models.DateField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    days = models.DecimalField(max_digits=7, decimal_places=1, help_text="+ credit, − debit")
    period = models.CharField(max_length=10, blank=True, help_text="Credit period, e.g. 2026 or 2026-03")
    application = models.OneToOneField(LeaveApplication, null=True, blank=True, on_delete=models.CASCADE,
                                       related_name="entry")
    remarks = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["date", "id"]
        verbose_name = "leave ledger entry"
        verbose_name_plural = "leave ledger"
        constraints = [
            models.UniqueConstraint(fields=["employee", "leave_type", "period"], condition=Q(kind="credit"),
                                    name="one_credit_per_period"),
            models.UniqueConstraint(fields=["employee", "leave_type"], condition=Q(kind="opening"),
                                    name="one_opening_balance"),
        ]

    def __str__(self):
        return f"{self.employee.name} {self.leave_type.code} {self.get_kind_display()} {num(self.days)}"


def lapse_amount(leave_type, bal: Decimal) -> Decimal:
    """What year-end closing takes away from a positive balance under this type's carry-forward rule."""
    if bal <= 0:
        return Decimal("0")
    if not leave_type.carry_forward:
        return bal
    if leave_type.max_carry_forward is not None and bal > leave_type.max_carry_forward:
        return bal - leave_type.max_carry_forward
    return Decimal("0")


def _raw_balance(employee, leave_type, upto=None) -> Decimal:
    qs = LeaveEntry.objects.filter(employee=employee, leave_type=leave_type)
    if upto:
        qs = qs.filter(date__lte=upto)
    return qs.aggregate(s=Sum("days"))["s"] or Decimal("0")


def _unclosed_lapse(employee, leave_type, on: date) -> Decimal:
    """Lapse still due from earlier years that ended before `on` but were not closed yet.

    Without this, a new year's quota is added on top of last year's unused casual leave until someone
    runs year-end closing, and the employee could take both.
    """
    total = Decimal("0")
    for y in LeaveYear.objects.filter(status=LeaveYear.Status.OPEN, end_date__lt=on).order_by("start_date"):
        total += lapse_amount(leave_type, _raw_balance(employee, leave_type, y.end_date) - total)
    return total


def balance(employee, leave_type, upto: date | None = None) -> Decimal:
    """Leave balance on `upto` (default today), as if every finished year had been closed."""
    on = upto or timezone.localdate()
    return _raw_balance(employee, leave_type, upto) - _unclosed_lapse(employee, leave_type, on)


def balances_for(employee) -> dict:
    rows = LeaveEntry.objects.filter(employee=employee).values("leave_type").annotate(s=Sum("days"))
    out = {r["leave_type"]: r["s"] or Decimal("0") for r in rows}
    if LeaveYear.objects.filter(status=LeaveYear.Status.OPEN, end_date__lt=timezone.localdate()).exists():
        for lt in LeaveType.objects.filter(pk__in=out):
            out[lt.pk] -= _unclosed_lapse(employee, lt, timezone.localdate())
    return out
