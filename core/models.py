from django.conf import settings
from django.core.cache import cache
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
                                   on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        from .audit import get_current_user

        user = get_current_user()
        if user is not None:
            if not self.pk:
                self.created_by = user
            self.updated_by = user
        super().save(*args, **kwargs)


# ------------------------------------------------------------------ System
class FeatureFlag(models.Model):
    GROUPS = [("module", "Module"), ("feature", "Feature"), ("report", "Report")]

    key = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    group = models.CharField(max_length=20, choices=GROUPS, default="feature")
    description = models.CharField(max_length=255, blank=True)
    enabled = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["group", "order", "name"]
        verbose_name = "feature switch"

    def __str__(self):
        return f"{self.name} ({'ON' if self.enabled else 'OFF'})"


class AuditLog(models.Model):
    ACTIONS = [
        ("create", "Created"), ("update", "Updated"), ("delete", "Deleted"),
        ("login", "Login"), ("logout", "Logout"), ("login_failed", "Login failed"),
        ("toggle", "Feature switch"), ("export", "Export"), ("other", "Other"),
    ]

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=20, choices=ACTIONS, db_index=True)
    model_label = models.CharField(max_length=80, blank=True)
    object_id = models.CharField(max_length=40, blank=True)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    description = models.CharField(max_length=255, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.timestamp:%d-%m-%Y %H:%M} {self.user} {self.action} {self.object_repr}"


class SiteSetting(models.Model):
    """Single-row organisation settings, editable by the Super Admin."""

    org_name = models.CharField("Organisation name", max_length=120, default="Police-15")
    org_subtitle = models.CharField("Subtitle", max_length=160, default="HR & Leave Management System")
    district = models.CharField(max_length=80, blank=True, default="")
    logo = models.ImageField(upload_to="branding/", blank=True)
    retirement_age = models.PositiveSmallIntegerField(default=60)
    retirement_alert_months = models.PositiveSmallIntegerField(
        "Retirement alert (months)", default=6,
        help_text="Itne maheene pehle retirement ka alert dashboard par aaye.")
    long_posting_years = models.PositiveSmallIntegerField(
        "Long posting limit (years)", default=3,
        help_text="Is se zyada arse se posted log 'Long Posting' report mein aayenge.")
    report_footer = models.CharField(max_length=200, blank=True,
                                     default="Computer generated report — Police-15 HRMS")

    CACHE_KEY = "site_setting"

    class Meta:
        verbose_name = "organisation setting"

    def __str__(self):
        return self.org_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    @classmethod
    def get(cls):
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj


# ------------------------------------------------------------------ Master data
class Rank(models.Model):
    name = models.CharField(max_length=60, unique=True)
    short_name = models.CharField(max_length=15, blank=True)
    bps = models.PositiveSmallIntegerField("BPS", null=True, blank=True)
    sanctioned_strength = models.PositiveIntegerField(
        default=0, help_text="Police-15 par is rank ki manzoor shuda asamiyan (sanctioned posts).")
    order = models.PositiveSmallIntegerField(default=10, help_text="Chhota number pehle (seniority order).")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Shift(models.Model):
    name = models.CharField(max_length=40, unique=True)
    code = models.CharField(max_length=5, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    color = models.CharField(max_length=7, default="#2563eb", help_text="Badge ka rang (hex).")
    min_strength = models.PositiveSmallIntegerField(
        "Minimum nafri", default=0, help_text="Is shift mein kam se kam itne log duty par hone chahiye (0 = koi had nahi).")
    order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def timing(self):
        if self.start_time and self.end_time:
            return f"{self.start_time:%H:%M} – {self.end_time:%H:%M}"
        return ""


class Branch(models.Model):
    """Internal branch / section of Police-15 (Admin, Operation, IT ...)."""

    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=10, blank=True)
    order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "branches"

    def __str__(self):
        return self.name


class Designation(models.Model):
    """Duty / post held by an employee (Incharge, Call Operator ...), separate from rank."""

    name = models.CharField(max_length=80, unique=True)
    order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Unit(models.Model):
    """Other police units / stations — where an employee came from or went to."""

    name = models.CharField(max_length=120, unique=True)
    district = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
