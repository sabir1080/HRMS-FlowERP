import re

from django import forms

from core.forms import StyledFormMixin
from core.models import Branch, Designation, Rank, Shift, Unit

from .models import Employee, PostingStint


def normalize_mobile(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    if len(digits) == 11 and digits.startswith("03"):
        return f"{digits[:4]}-{digits[4:]}"
    return (value or "").strip()


def normalize_cnic(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 13:
        return f"{digits[:5]}-{digits[5:12]}-{digits[12]}"
    return (value or "").strip()


class EmployeeForm(StyledFormMixin, forms.ModelForm):
    new_designation = forms.CharField(
        label="Ya nayi designation likhein", required=False, max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "Maslan: Wireless Incharge"}),
        help_text="List mein na ho to yahan likhein; master file mein khud shamil ho jayegi.")
    new_branch = forms.CharField(
        label="Ya nayi branch likhein", required=False, max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "Maslan: Welfare Branch"}),
        help_text="List mein na ho to yahan likhein; master file mein khud shamil ho jayegi.")

    class Meta:
        model = Employee
        exclude = ["created_by", "updated_by"]
        widgets = {
            "present_address": forms.Textarea(attrs={"rows": 2}),
            "permanent_address": forms.Textarea(attrs={"rows": 2}),
            "remarks": forms.Textarea(attrs={"rows": 2}),
        }

    SECTIONS = [
        ("Personal", "user", ["name", "father_name", "cnic", "date_of_birth", "gender", "blood_group",
                              "domicile", "qualification", "photo"]),
        ("Service", "badge", ["belt_no", "personnel_no", "rank", "bps", "branch", "new_branch", "designation", "new_designation", "date_of_joining", "shift",
                              "service_status"]),
        ("Contact", "phone", ["mobile", "alternate_mobile", "whatsapp", "email", "emergency_name",
                              "emergency_relation", "emergency_mobile", "present_address", "permanent_address"]),
        ("Other", "note", ["remarks"]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rank"].queryset = Rank.objects.filter(is_active=True) | Rank.objects.filter(
            pk=getattr(self.instance, "rank_id", None))
        self.fields["shift"].queryset = Shift.objects.filter(is_active=True)
        self.fields["branch"].queryset = Branch.objects.filter(is_active=True) | Branch.objects.filter(
            pk=getattr(self.instance, "branch_id", None))
        self.fields["designation"].queryset = Designation.objects.filter(is_active=True) | \
            Designation.objects.filter(pk=getattr(self.instance, "designation_id", None))
        for f in ("mobile", "alternate_mobile", "whatsapp", "emergency_mobile"):
            self.fields[f].widget.attrs.update({"placeholder": "03XX-XXXXXXX", "inputmode": "tel"})
        self.fields["cnic"].widget.attrs.update({"placeholder": "12345-1234567-1", "inputmode": "numeric"})

    def sections(self):
        for title, icon, names in self.SECTIONS:
            yield title, icon, [self[n] for n in names if n in self.fields]

    def clean_cnic(self):
        cnic = normalize_cnic(self.cleaned_data.get("cnic"))
        dup = Employee.objects.filter(cnic=cnic).exclude(pk=self.instance.pk).first()
        if dup:
            raise forms.ValidationError(
                f"Yeh CNIC pehle se '{dup}' ke naam par darj hai. Dobara posting ke liye us ka profile kholein.")
        return cnic

    def clean_belt_no(self):
        belt = (self.cleaned_data.get("belt_no") or "").strip().upper()
        if belt:
            dup = Employee.objects.filter(belt_no=belt).exclude(pk=self.instance.pk).first()
            if dup:
                raise forms.ValidationError(f"Yeh belt no. pehle se '{dup}' ka hai.")
        return belt

    def _clean_mobile(self, name):
        return normalize_mobile(self.cleaned_data.get(name))

    def clean_mobile(self):
        return self._clean_mobile("mobile")

    def clean_alternate_mobile(self):
        return self._clean_mobile("alternate_mobile")

    def clean_whatsapp(self):
        return self._clean_mobile("whatsapp")

    def clean_emergency_mobile(self):
        return self._clean_mobile("emergency_mobile")

    # (fk field, typed-text field, master model)
    TYPED_MASTERS = (("branch", "new_branch", Branch), ("designation", "new_designation", Designation))

    @staticmethod
    def _master_name(field, text):
        name = " ".join((text or "").split())
        if name.islower():
            name = name.title()  # "call taker" -> "Call Taker"; mixed case (e.g. "IT Cell") is kept
        if field == "branch" and name and not name.lower().endswith("branch"):
            name = f"{name} Branch"  # "welfare" -> "welfare Branch", matching "Admin Branch" etc.
        return name

    def clean(self):
        """A branch / designation typed in the form is picked from, or added to, its master list."""
        cleaned = super().clean()
        if self.errors:
            return cleaned
        for field, text_field, model in self.TYPED_MASTERS:
            name = self._master_name(field, cleaned.get(text_field))
            if not name:
                continue
            obj = model.objects.filter(name__iexact=name).first()
            if obj is None:
                obj = model.objects.create(name=name, order=100)
            elif not obj.is_active:
                obj.is_active = True
                obj.save(update_fields=["is_active"])
            cleaned[field] = obj
            setattr(self.instance, field, obj)
        return cleaned

    def clean_name(self):
        return " ".join((self.cleaned_data.get("name") or "").split()).title()

    def clean_father_name(self):
        return " ".join((self.cleaned_data.get("father_name") or "").split()).title()


class UnitChoiceMixin:
    """Pick an existing unit, or type a new one which is created on save."""

    unit_pairs = ()  # (fk_field, new_text_field)

    def setup_units(self):
        for fk, new in self.unit_pairs:
            if fk in self.fields:
                self.fields[fk].queryset = Unit.objects.filter(is_active=True)
                self.fields[fk].required = False

    def clean(self):
        cleaned = super().clean()
        for fk, new in self.unit_pairs:
            name = " ".join((cleaned.get(new) or "").split())
            if name:
                unit = Unit.objects.filter(name__iexact=name).first() or Unit.objects.create(name=name)
                cleaned[fk] = unit
        return cleaned


class PostingForm(UnitChoiceMixin, StyledFormMixin, forms.ModelForm):
    """New arrival at Police-15."""

    new_from_unit = forms.CharField(label="Ya naya unit likhein", required=False,
                                    widget=forms.TextInput(attrs={"placeholder": "Maslan: PS Saddar"}))
    unit_pairs = (("from_unit", "new_from_unit"),)

    class Meta:
        model = PostingStint
        fields = ["posting_date", "from_unit", "new_from_unit", "posting_order_no", "posting_order_date", "remarks"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_units()


class TransferForm(UnitChoiceMixin, StyledFormMixin, forms.ModelForm):
    """Departure from Police-15 (closes the open posting)."""

    new_to_unit = forms.CharField(label="Ya naya unit likhein", required=False,
                                  widget=forms.TextInput(attrs={"placeholder": "Maslan: SSU Karachi"}))
    unit_pairs = (("to_unit", "new_to_unit"),)

    class Meta:
        model = PostingStint
        fields = ["transfer_date", "transfer_reason", "to_unit", "new_to_unit", "transfer_order_no",
                  "transfer_order_date", "remarks"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_units()
        self.fields["transfer_date"].required = True
        self.fields["transfer_reason"].required = True
        self.fields["transfer_date"].widget.attrs["required"] = "required"
        self.fields["transfer_reason"].widget.attrs["required"] = "required"


class StintEditForm(UnitChoiceMixin, StyledFormMixin, forms.ModelForm):
    """Full correction of a posting record."""

    new_from_unit = forms.CharField(label="Ya naya 'came from' unit", required=False)
    new_to_unit = forms.CharField(label="Ya naya 'went to' unit", required=False)
    unit_pairs = (("from_unit", "new_from_unit"), ("to_unit", "new_to_unit"))

    class Meta:
        model = PostingStint
        fields = ["posting_date", "from_unit", "new_from_unit", "posting_order_no", "posting_order_date",
                  "transfer_date", "transfer_reason", "to_unit", "new_to_unit", "transfer_order_no",
                  "transfer_order_date", "remarks"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_units()


class EmployeeFilterForm(StyledFormMixin, forms.Form):
    STATUS = [("posted", "Police-15 par posted"), ("transferred", "Transferred out"), ("all", "Sab")]

    q = forms.CharField(required=False, widget=forms.TextInput(
        attrs={"placeholder": "Naam, CNIC, belt no. ya mobile...", "type": "search"}))
    posting = forms.ChoiceField(choices=STATUS, required=False, initial="posted")
    rank = forms.ModelChoiceField(queryset=Rank.objects.all(), required=False, empty_label="Tamam ranks")
    branch = forms.ModelChoiceField(queryset=Branch.objects.all(), required=False, empty_label="Tamam branches")
    designation = forms.ModelChoiceField(queryset=Designation.objects.all(), required=False,
                                         empty_label="Tamam designations")
    shift = forms.ModelChoiceField(queryset=Shift.objects.all(), required=False, empty_label="Tamam shifts")
    service_status = forms.ChoiceField(choices=[("", "Har status")] + list(Employee.ServiceStatus.choices),
                                       required=False)
