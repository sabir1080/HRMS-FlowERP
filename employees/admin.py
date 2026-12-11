from django.contrib import admin

from .models import ContactHistory, Employee, PostingStint


class PostingInline(admin.TabularInline):
    model = PostingStint
    extra = 0
    fk_name = "employee"


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("name", "belt_no", "rank", "cnic", "mobile", "service_status")
    list_filter = ("rank", "branch", "work_nature", "shift", "service_status")
    search_fields = ("name", "cnic", "belt_no", "mobile")
    inlines = [PostingInline]


admin.site.register(ContactHistory)
