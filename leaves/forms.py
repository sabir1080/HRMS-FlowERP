from decimal import Decimal

from django import forms
from django.utils import timezone

from core.forms import StyledFormMixin
from employees.models import Employee

from .models import ApprovalStep, LeaveApplication, LeaveType, LeaveYear


class EmployeeChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, e):
        belt = f" · {e.belt_no}" if e.belt_no else ""
        return f"{e.name} ({e.rank.short_name or e.rank.name}{belt})"


class LeaveApplicationForm(StyledFormMixin, forms.ModelForm):
    SUBMIT_CHOICES = [("pending", "Approval ke liye bhejein (online approval chain)"),
                      ("approved", "Seedha darj karein (sanction order mojood hai)")]

    employee = EmployeeChoiceField(queryset=Employee.objects.none())
    submit_as = forms.ChoiceField(label="Kaise darj karein", choices=SUBMIT_CHOICES, required=False,
                                  widget=forms.RadioSelect)

    class Meta:
        model = LeaveApplication
        fields = ["employee", "leave_type", "start_date", "end_date", "half_day", "reason", "order_no",
                  "order_date", "sanctioned_by", "address_during_leave", "certificate", "remarks"]

    def __init__(self, *args, approval_enabled=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["submit_as"].widget.attrs.pop("class", None)
        if not approval_enabled or self.instance.pk:
            del self.fields["submit_as"]
        else:
            self.fields["submit_as"].initial = "pending"
            # Validate as a pending request if that is what is being submitted.
            if self.data.get("submit_as", "pending") == "pending":
                self.instance.status = LeaveApplication.Status.PENDING
        qs = Employee.objects.select_related("rank").order_by("name")
        if not self.instance.pk:
            qs = qs.posted()
        self.fields["employee"].queryset = qs
        self.fields["leave_type"].queryset = LeaveType.objects.filter(is_active=True)
        self.fields["employee"].widget.attrs["data-employee-select"] = "1"
        self.fields["leave_type"].widget.attrs["data-leave-type"] = "1"
        if self.instance.pk:
            self.fields["employee"].disabled = True


class SelfLeaveForm(StyledFormMixin, forms.ModelForm):
    """Official applies for own leave (self-service). Always goes for approval."""

    class Meta:
        model = LeaveApplication
        fields = ["leave_type", "start_date", "end_date", "half_day", "reason", "address_during_leave", "certificate"]

    def __init__(self, *args, employee=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.employee = employee
        self.instance.status = LeaveApplication.Status.PENDING
        qs = LeaveType.objects.filter(is_active=True)
        if employee is not None:
            qs = qs.filter(gender__in=["", employee.gender])
        self.fields["leave_type"].queryset = qs
        self.fields["leave_type"].widget.attrs["data-leave-type"] = "1"
        self.fields["reason"].required = True


class ApprovalStepForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = ApprovalStep
        fields = ["order", "name", "approvers", "min_days", "leave_types", "is_active"]
        widgets = {"approvers": forms.CheckboxSelectMultiple, "leave_types": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from accounts.models import User

        self.fields["approvers"].queryset = User.objects.filter(is_active=True).exclude(role="viewer").order_by(
            "full_name", "username")
        self.fields["approvers"].label_from_instance = lambda u: f"{u.display_name} ({u.role_label})"
        for f in ("approvers", "leave_types"):
            self.fields[f].widget.attrs.pop("class", None)
            self.fields[f].widget.attrs.pop("required", None)


class LeaveTypeForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = LeaveType
        fields = ["name", "code", "description", "color", "credit_method", "annual_quota", "monthly_rate",
                  "prorate_yearly", "carry_forward", "max_carry_forward", "max_per_application", "max_per_month",
                  "allow_negative",
                  "allow_half_day", "requires_certificate", "gender", "order", "is_active"]
        widgets = {"color": forms.TextInput(attrs={"type": "color"})}


class AdjustmentForm(StyledFormMixin, forms.Form):
    employee = EmployeeChoiceField(queryset=Employee.objects.select_related("rank").order_by("name"))
    leave_type = forms.ModelChoiceField(queryset=LeaveType.objects.filter(is_active=True))
    days = forms.DecimalField(max_digits=6, decimal_places=1,
                              help_text="Credit ke liye + (maslan 5), katauti ke liye − (maslan -3).")
    date = forms.DateField(initial=timezone.localdate)
    remarks = forms.CharField(max_length=255, help_text="Wajah aur order no. zaroor likhein.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].widget.attrs["data-employee-select"] = "1"

    def clean_days(self):
        d = self.cleaned_data["days"]
        if d == 0:
            raise forms.ValidationError("Zero nahi ho sakta.")
        return d


class CancelForm(StyledFormMixin, forms.Form):
    cancel_reason = forms.CharField(label="Cancel karne ki wajah", max_length=200)


class LeaveFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Naam, belt no., order no…",
                                                                       "type": "search"}))
    leave_type = forms.ModelChoiceField(queryset=LeaveType.objects.all(), required=False, empty_label="Har qisam")
    year = forms.ModelChoiceField(queryset=LeaveYear.objects.all(), required=False, empty_label="Har saal")
    date_from = forms.DateField(required=False, label="From")
    date_to = forms.DateField(required=False, label="To")
    status = forms.ChoiceField(required=False, choices=[("approved", "Approved"), ("pending", "Pending"),
                                                         ("rejected", "Rejected"), ("cancelled", "Cancelled"),
                                                         ("all", "Sab")])
