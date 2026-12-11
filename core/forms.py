from django import forms

from .models import Branch, Rank, Shift, SiteSetting, Unit, WorkNature


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format="%Y-%m-%d")


class TimeInput(forms.TimeInput):
    input_type = "time"


class StyledFormMixin:
    """Adds the design-system CSS classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            self._style_field(field)

    @staticmethod
    def _style_field(field):
        w = field.widget
        if isinstance(field, forms.DateField) and not isinstance(w, DateInput):
            field.widget = w = DateInput(attrs=w.attrs)
        if isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "switch-input")
        elif isinstance(w, (forms.Select, forms.SelectMultiple)):
            w.attrs.setdefault("class", "input select")
        elif isinstance(w, forms.ClearableFileInput):
            w.attrs.setdefault("class", "input file")
        elif isinstance(w, forms.Textarea):
            w.attrs.setdefault("class", "input")
            w.attrs.setdefault("rows", 3)
        else:
            w.attrs.setdefault("class", "input")
        if field.required:
            w.attrs.setdefault("required", "required")


class RankForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Rank
        fields = ["name", "short_name", "bps", "sanctioned_strength", "order", "is_active"]


class ShiftForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Shift
        fields = ["name", "code", "start_time", "end_time", "color", "min_strength", "order", "is_active"]
        widgets = {"start_time": TimeInput(), "end_time": TimeInput(),
                   "color": forms.TextInput(attrs={"type": "color"})}


class BranchForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Branch
        fields = ["name", "order", "is_active"]


class WorkNatureForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = WorkNature
        fields = ["name", "order", "is_active"]


class UnitForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Unit
        fields = ["name", "district", "is_active"]


class SiteSettingForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = SiteSetting
        fields = ["org_name", "org_subtitle", "district", "logo", "retirement_age",
                  "retirement_alert_months", "long_posting_years", "report_footer"]


class AllowedComputerForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        from .models import AllowedComputer

        model = AllowedComputer
        fields = ["name", "ip", "note", "is_active"]
