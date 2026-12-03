from django.contrib import admin

from .models import AuditLog, Branch, Designation, FeatureFlag, Rank, Shift, SiteSetting, Unit


@admin.register(FeatureFlag)
class FeatureFlagAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "group", "enabled")
    list_filter = ("group", "enabled")
    list_editable = ("enabled",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "action", "model_label", "object_repr", "ip")
    list_filter = ("action", "model_label")
    search_fields = ("object_repr", "description")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register([Rank, Shift, Branch, Designation, Unit, SiteSetting])
admin.site.site_header = "Police-15 HRMS — Technical Admin"
