from django.contrib import admin

from .models import LeaveApplication, LeaveEntry, LeaveType, LeaveYear


@admin.register(LeaveType)
class LeaveTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "credit_method", "annual_quota", "monthly_rate", "carry_forward", "is_active")


@admin.register(LeaveApplication)
class LeaveApplicationAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "days", "status")
    list_filter = ("leave_type", "status", "year")
    search_fields = ("employee__name", "order_no")


@admin.register(LeaveEntry)
class LeaveEntryAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "date", "kind", "days", "period")
    list_filter = ("leave_type", "kind", "year")


admin.site.register(LeaveYear)
