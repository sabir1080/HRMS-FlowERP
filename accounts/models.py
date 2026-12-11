from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        SUPERADMIN = "superadmin", "Super Admin"
        ADMIN = "admin", "Admin (Officer)"
        CLERK = "clerk", "Clerk / Data Entry"
        VIEWER = "viewer", "Viewer (Reports only)"
        EMPLOYEE = "employee", "Employee (Self-service)"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VIEWER)
    employee = models.OneToOneField(
        "employees.Employee", null=True, blank=True, on_delete=models.SET_NULL, related_name="user_account",
        help_text="Official ka apna login: woh apni chhutti apply kar sake aur apna roster/haazri dekh sake.")
    full_name = models.CharField(max_length=120, blank=True)
    designation = models.CharField(max_length=80, blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    # Set when the login was switched off because the linked employee left Police-15, Calling Center;
    # the login comes back by itself on a new posting. Cleared whenever the account is switched on again.
    disabled_by_transfer = models.BooleanField(default=False, editable=False)

    class Meta:
        verbose_name = "user"
        ordering = ["username"]

    def __str__(self):
        return self.full_name or self.username

    def save(self, *args, **kwargs):
        if self.is_active and self.disabled_by_transfer:
            self.disabled_by_transfer = False
            uf = kwargs.get("update_fields")
            if uf is not None:
                kwargs["update_fields"] = set(uf) | {"disabled_by_transfer"}
        super().save(*args, **kwargs)

    @property
    def is_super_admin(self) -> bool:
        return self.is_superuser or self.role == self.Role.SUPERADMIN

    @property
    def display_name(self) -> str:
        return self.full_name or self.get_full_name() or self.username

    @property
    def initials(self) -> str:
        parts = self.display_name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "U"

    @property
    def role_label(self) -> str:
        if self.is_superuser:
            return "Super Admin"
        return self.get_role_display()
