from datetime import date

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.utils import timezone

from core.models import Branch, Rank, Shift, SiteSetting, TimeStampedModel, Unit, WorkNature

cnic_validator = RegexValidator(r"^\d{5}-\d{7}-\d$", "CNIC ka format: 12345-1234567-1")
mobile_validator = RegexValidator(r"^03\d{2}-\d{7}$", "Mobile ka format: 03XX-XXXXXXX")
phone_validator = RegexValidator(r"^0\d{2,4}-?\d{6,8}$",
                                 "Mobile (03XX-XXXXXXX) ya landline (021-XXXXXXXX) likhein")


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + years, day=28)


def duration_parts(days: int):
    years, rem = divmod(max(days, 0), 365)
    months, days = divmod(rem, 30)
    return years, months, days


def duration_text(days: int) -> str:
    y, m, d = duration_parts(days)
    parts = []
    if y:
        parts.append(f"{y}y")
    if m:
        parts.append(f"{m}m")
    if d or not parts:
        parts.append(f"{d}d")
    return " ".join(parts)


class EmployeeQuerySet(models.QuerySet):
    def with_posting(self):
        open_stint = PostingStint.objects.filter(employee=OuterRef("pk"), transfer_date__isnull=True)
        return self.annotate(
            is_posted=Exists(open_stint),
            current_posting_date=Subquery(open_stint.values("posting_date")[:1]),
            deputed_from_name=Subquery(open_stint.values("from_unit__name")[:1]),
            stint_count=Count("stints", distinct=True),
        )

    def posted(self):
        open_stint = PostingStint.objects.filter(employee=OuterRef("pk"), transfer_date__isnull=True)
        return self.filter(Exists(open_stint))

    def posted_between(self, start, end):
        """Posted at Police-15, Calling Center on at least one day between start and end."""
        stint = PostingStint.objects.filter(employee=OuterRef("pk"), posting_date__lte=end).filter(
            Q(transfer_date__isnull=True) | Q(transfer_date__gte=start))
        return self.filter(Exists(stint))

    def posted_on(self, on_date):
        stint = PostingStint.objects.filter(employee=OuterRef("pk"), posting_date__lte=on_date).filter(
            Q(transfer_date__isnull=True) | Q(transfer_date__gt=on_date))
        return self.filter(Exists(stint))


class Employee(TimeStampedModel):
    class Gender(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    class BloodGroup(models.TextChoices):
        A_POS = "A+", "A+"
        A_NEG = "A-", "A-"
        B_POS = "B+", "B+"
        B_NEG = "B-", "B-"
        AB_POS = "AB+", "AB+"
        AB_NEG = "AB-", "AB-"
        O_POS = "O+", "O+"
        O_NEG = "O-", "O-"

    class ServiceStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        RETIRED = "retired", "Retired"
        DECEASED = "deceased", "Deceased / Shaheed"
        DISMISSED = "dismissed", "Dismissed"
        RESIGNED = "resigned", "Resigned"

    # --- Personal
    photo = models.ImageField(upload_to="employees/photos/", blank=True)
    name = models.CharField(max_length=120, db_index=True)
    father_name = models.CharField("Father / Husband name", max_length=120, blank=True)
    cnic = models.CharField("CNIC", max_length=15, unique=True, validators=[cnic_validator])
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices, default=Gender.MALE)
    blood_group = models.CharField(max_length=3, choices=BloodGroup.choices, blank=True)
    domicile = models.CharField("Domicile (district)", max_length=60, blank=True)
    qualification = models.CharField(max_length=80, blank=True)

    # --- Contact
    mobile = models.CharField("Contact 1", max_length=12, blank=True, validators=[mobile_validator])
    alternate_mobile = models.CharField("Contact 2", max_length=13, blank=True, validators=[phone_validator],
                                        help_text="Mobile ya ghar / office ka landline.")
    whatsapp = models.CharField("WhatsApp number", max_length=12, blank=True, validators=[mobile_validator])
    email = models.EmailField(blank=True)
    emergency_name = models.CharField("Emergency contact name", max_length=120, blank=True)
    emergency_relation = models.CharField("Relation", max_length=40, blank=True)
    emergency_mobile = models.CharField("Emergency mobile", max_length=12, blank=True, validators=[mobile_validator])
    present_address = models.TextField(blank=True)
    permanent_address = models.TextField(blank=True)

    # --- Service
    belt_no = models.CharField("Belt / Badge no.", max_length=20, blank=True, db_index=True)
    personnel_no = models.CharField("Personnel no.", max_length=30, blank=True)
    rank = models.ForeignKey(Rank, on_delete=models.PROTECT, related_name="employees")
    bps = models.PositiveSmallIntegerField("BPS", null=True, blank=True,
                                           help_text="Khali chhor dein to rank ka BPS istemal hoga.")
    date_of_joining = models.DateField("Date of appointment in service", null=True, blank=True)
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees",
                              help_text="Mojooda shift (Police-15, Calling Center par).")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True, related_name="employees")
    work_nature = models.ForeignKey(WorkNature, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="employees", verbose_name="Nature of work")
    service_status = models.CharField(max_length=20, choices=ServiceStatus.choices, default=ServiceStatus.ACTIVE)
    remarks = models.TextField(blank=True)

    objects = EmployeeQuerySet.as_manager()

    CONTACT_FIELDS = ("mobile", "alternate_mobile", "whatsapp")

    class Meta:
        ordering = ["rank__order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["belt_no"], condition=~Q(belt_no=""), name="unique_belt_no"),
        ]

    def __str__(self):
        belt = f" ({self.belt_no})" if self.belt_no else ""
        return f"{self.rank.short_name or self.rank.name if self.rank_id else ''} {self.name}{belt}".strip()

    def save(self, *args, **kwargs):
        from core.audit import get_current_user

        old = None
        if self.pk:
            old = Employee.objects.filter(pk=self.pk).values(*self.CONTACT_FIELDS).first()
        super().save(*args, **kwargs)
        if old:
            for f in self.CONTACT_FIELDS:
                new_val = getattr(self, f) or ""
                if (old[f] or "") != new_val:
                    ContactHistory.objects.create(employee=self, field=f, old_value=old[f] or "",
                                                  new_value=new_val, changed_by=get_current_user())

    # --- Derived values
    @property
    def effective_bps(self):
        return self.bps or (self.rank.bps if self.rank_id else None)

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        t = timezone.localdate()
        b = self.date_of_birth
        return t.year - b.year - ((t.month, t.day) < (b.month, b.day))

    @property
    def retirement_date(self):
        if not self.date_of_birth:
            return None
        return add_years(self.date_of_birth, SiteSetting.get().retirement_age)

    @property
    def service_length(self):
        if not self.date_of_joining:
            return ""
        return duration_text((timezone.localdate() - self.date_of_joining).days)

    @property
    def current_stint(self):
        if not hasattr(self, "_current_stint"):
            self._current_stint = self.stints.filter(transfer_date__isnull=True).first()
        return self._current_stint

    @property
    def posted_now(self) -> bool:
        if hasattr(self, "is_posted"):
            return self.is_posted
        return self.current_stint is not None

    @property
    def total_p15_days(self) -> int:
        return sum(s.duration_days for s in self.stints.all())

    @property
    def total_p15_text(self) -> str:
        return duration_text(self.total_p15_days)

    @property
    def deputed_from(self):
        """Unit this employee came from (is deputed from) for the current (or latest) posting."""
        if hasattr(self, "deputed_from_name"):
            return self.deputed_from_name or ""
        stints = self.stints.select_related("from_unit").order_by("-posting_date")
        stint = stints.filter(transfer_date__isnull=True).first() or stints.first()
        return stint.from_unit.name if stint and stint.from_unit else ""

    @property
    def missing_fields(self):
        checks = [("photo", "Photo"), ("mobile", "Contact 1"), ("date_of_birth", "Date of birth"),
                  ("blood_group", "Blood group"), ("belt_no", "Belt no."), ("father_name", "Father name"),
                  ("emergency_mobile", "Emergency contact"), ("date_of_joining", "Appointment date"),
                  ("shift_id", "Shift")]
        return [label for f, label in checks if not getattr(self, f)]


class ContactHistory(models.Model):
    FIELD_LABELS = {"mobile": "Contact 1", "alternate_mobile": "Contact 2", "whatsapp": "WhatsApp"}

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="contact_history")
    field = models.CharField(max_length=30)
    old_value = models.CharField(max_length=20, blank=True)
    new_value = models.CharField(max_length=20, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-changed_at"]
        verbose_name_plural = "contact history"

    @property
    def field_label(self):
        return self.FIELD_LABELS.get(self.field, self.field)


class PostingStint(TimeStampedModel):
    """One continuous period of posting at Police-15, Calling Center (arrival -> departure)."""

    class Reason(models.TextChoices):
        TRANSFER = "transfer", "Transfer"
        ATTACHMENT = "attachment", "Attachment"
        DEPUTATION = "deputation", "Deputation"
        TRAINING = "training", "Training / Course"
        SUSPENSION = "suspension", "Suspension (Lines/HQ)"
        RETIREMENT = "retirement", "Retirement"
        DEATH = "death", "Death / Shahadat"
        DISMISSAL = "dismissal", "Dismissal / Removal"
        RESIGNATION = "resignation", "Resignation"
        OTHER = "other", "Other"

    REASON_TO_STATUS = {
        "retirement": Employee.ServiceStatus.RETIRED,
        "death": Employee.ServiceStatus.DECEASED,
        "dismissal": Employee.ServiceStatus.DISMISSED,
        "resignation": Employee.ServiceStatus.RESIGNED,
        "suspension": Employee.ServiceStatus.SUSPENDED,
    }

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="stints")

    # Arrival at Police-15, Calling Center
    posting_date = models.DateField("Police-15 joining date",
                                    help_text="Police-15, Calling Center par aamad (joining) ki tareekh.")
    from_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="sent_stints", verbose_name="Unit",
                                  help_text="Woh unit / district jahan se deputation par aaya.")
    posting_order_no = models.CharField("Posting order no.", max_length=60, blank=True)
    posting_order_date = models.DateField("Posting order date", null=True, blank=True)

    # Departure from Police-15, Calling Center
    transfer_date = models.DateField("Transfer date (Police-15, Calling Center se rawangi)", null=True, blank=True)
    to_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="received_stints", verbose_name="Went to")
    transfer_order_no = models.CharField("Transfer order no.", max_length=60, blank=True)
    transfer_order_date = models.DateField("Transfer order date", null=True, blank=True)
    transfer_reason = models.CharField("Reason", max_length=20, choices=Reason.choices, blank=True)

    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-posting_date"]
        verbose_name = "posting / transfer"
        constraints = [
            models.UniqueConstraint(fields=["employee"], condition=Q(transfer_date__isnull=True),
                                    name="one_open_stint_per_employee"),
        ]

    def __str__(self):
        end = f"{self.transfer_date:%d-%m-%Y}" if self.transfer_date else "present"
        return f"{self.employee.name}: {self.posting_date:%d-%m-%Y} → {end}"

    def clean(self):
        errors = {}
        today = timezone.localdate()
        if self.posting_date and self.posting_date > today:
            errors["posting_date"] = "Posting date aane wali tareekh nahi ho sakti."
        if self.transfer_date:
            if self.posting_date and self.transfer_date < self.posting_date:
                errors["transfer_date"] = "Transfer date posting date se pehle nahi ho sakti."
            if self.transfer_date > today:
                errors["transfer_date"] = "Transfer date aane wali tareekh nahi ho sakti."
            if not self.transfer_reason:
                errors["transfer_reason"] = "Rawangi ki wajah zaroori hai."
        elif self.transfer_reason or self.to_unit_id or self.transfer_order_no:
            errors["transfer_date"] = "Transfer ki tafseel di hai to transfer date bhi dein."
        if errors:
            raise ValidationError(errors)

        if self.employee_id and self.posting_date:
            this_end = self.transfer_date or date.max
            others = PostingStint.objects.filter(employee_id=self.employee_id).exclude(pk=self.pk)
            for o in others:
                o_end = o.transfer_date or date.max
                if self.posting_date <= o_end and o.posting_date <= this_end:
                    if o.transfer_date is None and self.transfer_date is None:
                        msg = ("Yeh employee pehle se Police-15, Calling Center par posted hai "
                               f"({o.posting_date:%d-%m-%Y} se). Pehle us ka transfer darj karein.")
                    else:
                        o_end_txt = f"{o.transfer_date:%d-%m-%Y}" if o.transfer_date else "ab tak"
                        msg = (f"Yeh dates pichli posting ({o.posting_date:%d-%m-%Y} se {o_end_txt}) "
                               "se takra rahi hain.")
                    raise ValidationError(msg)

        if self.pk and self.employee_id:
            old = PostingStint.objects.filter(pk=self.pk).values("posting_date", "transfer_date").first()
            if old:
                stranded = leaves_left_uncovered(self.employee_id, old["posting_date"], old["transfer_date"],
                                                 exclude_stint=self.pk,
                                                 new_range=(self.posting_date, self.transfer_date))
                if stranded:
                    a = stranded[0]
                    raise ValidationError(
                        f"Is employee ki {a.leave_type.code} chhutti {a.start_date:%d-%m-%Y} se {a.end_date:%d-%m-%Y} "
                        "tak darj hai, jo is posting ki nayi tareekhon se bahar reh jayegi. Pehle chhutti ki tareekh "
                        "theek karein ya cancel karein, phir posting / transfer darj karein.")

    @property
    def is_open(self):
        return self.transfer_date is None

    @property
    def duration_days(self) -> int:
        end = self.transfer_date or timezone.localdate()
        return (end - self.posting_date).days

    @property
    def duration(self) -> str:
        return duration_text(self.duration_days)


def leaves_left_uncovered(employee_id, old_start, old_end, exclude_stint=None, new_range=None):
    """Active leaves inside a posting's old dates that would no longer fall inside any posting.

    new_range=(start, end or None) is the posting's new dates; None means the posting is being deleted.
    """
    from django.apps import apps

    if not apps.is_installed("leaves"):
        return []
    LeaveApplication = apps.get_model("leaves", "LeaveApplication")
    end = old_end or date.max
    leaves = LeaveApplication.objects.filter(employee_id=employee_id, status__in=("approved", "pending"),
                                             start_date__lte=end, end_date__gte=old_start).select_related("leave_type")
    ranges = [(s.posting_date, s.transfer_date or date.max) for s in
              PostingStint.objects.filter(employee_id=employee_id).exclude(pk=exclude_stint)]
    if new_range and new_range[0]:
        ranges.append((new_range[0], new_range[1] or date.max))
    return [a for a in leaves if not any(a.start_date >= r0 and a.end_date <= r1 for r0, r1 in ranges)]
