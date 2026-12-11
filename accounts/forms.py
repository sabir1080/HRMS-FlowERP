from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from core.forms import StyledFormMixin

from .models import User


class LoginForm(StyledFormMixin, AuthenticationForm):
    def clean(self):
        from django.conf import settings

        from core import security

        username = self.cleaned_data.get("username", "")
        if username and security.is_locked(username):
            raise forms.ValidationError(
                f"Bohat dafa ghalat password. Yeh account {settings.LOGIN_LOCK_MINUTES} minute ke liye band hai. "
                "Baad mein koshish karein ya Super Admin se rabta karein.", code="locked")
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            if username:
                security.record_failure(username)
            raise
        security.clear_failures(username)
        return cleaned


class UserForm(StyledFormMixin, forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput, required=False,
                                help_text="Kam az kam 8 huroof. Edit karte waqt khali chhor dein to purana password rahega.")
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


class FirstSetupForm(StyledFormMixin, forms.Form):
    """Creates the first Super Admin on a fresh install (replaces the old create_admin.bat)."""

    full_name = forms.CharField(label="Aap ka naam", max_length=120, required=False)
    username = forms.CharField(label="Username", max_length=150,
                               help_text="Login ke liye, maslan admin. Sirf angrezi huroof aur number.")
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput,
                                help_text="Kam az kam 8 huroof. Isay kagaz par likh kar mehfooz rakhein.")
    password2 = forms.CharField(label="Password dobara", widget=forms.PasswordInput)

    def clean_username(self):
        name = self.cleaned_data["username"].strip()
        User.username_validator(name)
        if User.objects.filter(username__iexact=name).exists():
            raise forms.ValidationError("Yeh username pehle se mojood hai.")
        return name

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2:
            if p1 != p2:
                self.add_error("password2", "Dono passwords ek jaise nahi hain.")
            else:
                try:
                    password_validation.validate_password(p1, User(username=cleaned.get("username", "")))
                except forms.ValidationError as e:
                    self.add_error("password1", e)
        return cleaned

    def save(self):
        d = self.cleaned_data
        return User.objects.create_superuser(username=d["username"], password=d["password1"], email="",
                                             full_name=d.get("full_name", ""), role=User.Role.SUPERADMIN)
