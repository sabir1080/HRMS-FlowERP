from django.contrib import admin

from .models import AttendanceRecord, EmployeeRotation, RosterEntry, RotationPattern

admin.site.register([RotationPattern, EmployeeRotation])


@admin.register(RosterEntry)
class RosterEntryAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "shift", "is_off", "manual")
    list_filter = ("shift", "is_off")


@admin.register(AttendanceRecord)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "shift", "status", "marked_by")
    list_filter = ("status", "shift")
