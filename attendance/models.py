import re
from datetime import date

from django.core.exceptions import ValidationError
from django.db import models

from core.models import Shift
from employees.models import Employee

OFF = "O"


def expand_sequence(text: str) -> list[str]:
    """'M*6, O, E*6, O' -> ['M','M','M','M','M','M','O','E',...]"""
    out = []
    for part in re.split(r"[,\s]+", (text or "").strip().upper()):
        if not part:
            continue
        m = re.fullmatch(r"([A-Z0-9]+)(?:\*(\d+))?", part)
        if not m:
            raise ValidationError(f"'{part}' samajh nahi aaya. Maslan likhein: M*6, O, E*6, O")
        out.extend([m.group(1)] * int(m.group(2) or 1))
    return out


class RotationPattern(models.Model):
    """A repeating duty cycle, e.g. one week Morning, one week Evening, one week Night with a rest day."""

    name = models.CharField(max_length=80, unique=True)
    sequence = models.CharField(
        max_length=500,
        help_text="Shift codes har din ke liye, comma se alag. O = chhutti/rest. '*' se dohrayein. "
                  "Maslan: M*6, O, E*6, O, N*6, O (21 din ka cycle).")
    description = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        codes = expand_sequence(self.sequence)
        if not codes:
            raise ValidationError({"sequence": "Kam az kam ek din likhein."})
        valid = set(Shift.objects.exclude(code="").values_list("code", flat=True)) | {OFF}
        bad = sorted(set(codes) - valid)
        if bad:
            raise ValidationError({"sequence": f"Yeh codes kisi shift ke nahi: {', '.join(bad)}. "
                                               f"Mojooda codes: {', '.join(sorted(valid))}"})

    @property
    def codes(self):
        return expand_sequence(self.sequence)

    @property
    def cycle_days(self):
        return len(self.codes)


class EmployeeRotation(models.Model):
    employee = models.OneToOneField(Employee, on_delete=models.CASCADE, related_name="rotation")
    pattern = models.ForeignKey(RotationPattern, on_delete=models.CASCADE, related_name="assignments")
    anchor_date = models.DateField(help_text="Is tareekh ko employee cycle ke pehle din par hoga. "
                                             "Group A/B/C ke liye mukhtalif tareekhein dein.")

    def code_on(self, d: date) -> str:
        codes = self.pattern.codes
        return codes[(d - self.anchor_date).days % len(codes)]


class RosterEntry(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="roster")
    date = models.DateField(db_index=True)
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    is_off = models.BooleanField(default=False)
    note = models.CharField(max_length=120, blank=True)
    manual = models.BooleanField(default=False, help_text="Haath se badla gaya (dobara generate par nahi badlega).")

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="one_roster_entry_per_day")]
        verbose_name_plural = "roster entries"

    @property
    def code(self):
        if self.is_off:
            return OFF
        return self.shift.code if self.shift_id and self.shift.code else (self.shift.name[:1] if self.shift_id else "")


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "P", "Present"
        LATE = "L", "Late"
        ABSENT = "A", "Absent"
        LEAVE = "LV", "On Leave"
        OFF = "O", "Rest / Off"
        OUTSIDE = "D", "Duty outside"

    TONES = {"P": "good", "L": "warning", "A": "critical", "LV": "primary", "O": "neutral", "D": "gold"}

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(db_index=True, help_text="Shift shuru hone ki tareekh (night shift bhi).")
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=2, choices=Status.choices)
    time_in = models.TimeField(null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="one_attendance_per_day")]

    def __str__(self):
        return f"{self.employee.name} {self.date:%d-%m-%Y} {self.status}"

    @property
    def tone(self):
        return self.TONES.get(self.status, "neutral")
