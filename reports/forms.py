from django import forms
from django.utils import timezone

from core.forms import StyledFormMixin
from core.models import Branch, Designation, Rank, Shift


def _year_choices():
    y = timezone.localdate().year
    return [(i, i) for i in range(y, y - 15, -1)]


class ReportFilterForm(StyledFormMixin, forms.Form):
    """All possible report filters; each report shows only the ones it declares."""

    on_date = forms.DateField(label="Date", required=False)
    date_from = forms.DateField(label="From", required=False)
    date_to = forms.DateField(label="To", required=False)
    year = forms.TypedChoiceField(label="Year", coerce=int, required=False, choices=_year_choices)
    rank = forms.ModelChoiceField(label="Rank", queryset=Rank.objects.all(), required=False, empty_label="Tamam ranks")
    branch = forms.ModelChoiceField(label="Branch", queryset=Branch.objects.all(), required=False,
                                    empty_label="Tamam branches")
    designation = forms.ModelChoiceField(label="Designation", queryset=Designation.objects.all(), required=False,
                                         empty_label="Tamam designations")
    shift = forms.ModelChoiceField(label="Shift", queryset=Shift.objects.all(), required=False,
                                   empty_label="Tamam shifts")
    reason = forms.ChoiceField(label="Reason", required=False)
    blood_group = forms.ChoiceField(label="Blood group", required=False)
    service_status = forms.ChoiceField(label="Status", required=False)
    months = forms.IntegerField(label="Months", required=False, min_value=1, max_value=120)
    years = forms.IntegerField(label="Years", required=False, min_value=1, max_value=40)
    min_count = forms.IntegerField(label="Kam az kam postings", required=False, min_value=2, max_value=20)

    def __init__(self, *args, visible=(), **kwargs):
        from .registry import EXTRA_FILTERS

        super().__init__(*args, **kwargs)
        # Filters registered by modules (leave type, leave year, ...)
        for name in visible:
            if name in EXTRA_FILTERS and name not in self.fields:
                self.fields[name] = EXTRA_FILTERS[name]()
                self._style_field(self.fields[name])
        from employees.models import Employee, PostingStint

        self.fields["reason"].choices = [("", "Har wajah")] + list(PostingStint.Reason.choices)
        self.fields["blood_group"].choices = [("", "Tamam groups")] + list(Employee.BloodGroup.choices)
        self.fields["service_status"].choices = [("", "Har status")] + list(Employee.ServiceStatus.choices)
        for name in list(self.fields):
            if name not in visible:
                del self.fields[name]
