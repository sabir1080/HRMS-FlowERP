from django import forms

from core.forms import StyledFormMixin

from .models import EmployeePay, PayHead, PayScale, PaySetting


class PayHeadForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = PayHead
        fields = ["name", "code", "kind", "calc", "value", "bps_from", "bps_to", "prorate", "order", "is_active",
                  "description"]

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class PayScaleForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = PayScale
        fields = ["bps", "minimum", "increment", "maximum", "stages"]


class PaySettingForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = PaySetting
        fields = ["deduct_absent", "unpaid_leave_codes", "payslip_note"]


class EmployeePayForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = EmployeePay
        fields = ["basic_pay", "personal_pay", "on_payroll", "payment_mode", "bank_name", "branch", "account_no",
                  "gpf_no", "ntn", "remarks"]


class AdjustmentLineForm(StyledFormMixin, forms.Form):
    kind = forms.ChoiceField(label="Qisam", choices=PayHead.Kind.choices)
    name = forms.CharField(label="Tafseel", max_length=80, widget=forms.TextInput(
        attrs={"placeholder": "Maslan: Arrears Jan, Overpayment recovery"}))
    amount = forms.IntegerField(label="Raqam (Rs)", min_value=1)


class RunCreateForm(StyledFormMixin, forms.Form):
    month = forms.CharField(label="Mahina", widget=forms.TextInput(attrs={"type": "month"}))

    def clean_month(self):
        from datetime import datetime

        try:
            return datetime.strptime(self.cleaned_data["month"], "%Y-%m").date()
        except ValueError:
            raise forms.ValidationError("Mahina chunein.")
