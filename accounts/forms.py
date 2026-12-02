from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from core.forms import StyledFormMixin

from .models import User


class LoginForm(StyledFormMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "Username ya password ghalat hai.",
        "inactive": "Yeh account band hai.",
    }

    def clean(self):
        from core.audit import client_ip

        from .security import ADMIN_IP_MESSAGE, clear_failures, ip_allowed_for, lock_message, record_failure

        username = (self.cleaned_data.get("username") or "").strip()
        ip = client_ip(self.request) if self.request else None
        msg = lock_message(username, ip)
        if msg:
            raise forms.ValidationError(msg, code="locked")
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            record_failure(username, ip)
            raise
        if not ip_allowed_for(self.get_user(), ip):
            raise forms.ValidationError(ADMIN_IP_MESSAGE, code="ip_not_allowed")
        clear_failures(username)
        return cleaned


class UserForm(StyledFormMixin, forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput, required=False,
                                help_text="Kam az kam 10 huroof, harf aur number dono. Edit karte waqt khali chhor dein to purana password rahega.")
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput, required=False)

    class Meta:
        model = User
        fields = ["username", "full_name", "designation", "mobile", "role", "employee", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from employees.models import Employee

        self.fields["employee"].queryset = Employee.objects.select_related("rank").order_by("name")
        self.fields["employee"].label = "Linked employee"
        self.fields["employee"].required = False
        if not self.instance.pk:
            self.fields["password1"].required = True
            self.fields["password2"].required = True

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("role") == User.Role.EMPLOYEE and not cleaned.get("employee"):
            self.add_error("employee", "Employee (self-service) login ke liye employee chunna zaroori hai.")
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "Dono passwords ek jaise nahi hain.")
            else:
                try:
                    password_validation.validate_password(p1, self.instance)
                except forms.ValidationError as e:
                    self.add_error("password1", e)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user
