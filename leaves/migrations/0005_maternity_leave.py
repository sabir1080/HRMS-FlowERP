"""Add Maternity Leave (female employees only). Editable from Leave Settings."""
from decimal import Decimal

from django.db import migrations

MATERNITY = {
    "code": "MAT", "name": "Maternity Leave", "color": "#db2777", "order": 4,
    "description": "Sirf female employees. Full pay, saal mein zyada se zyada 90 din, medical certificate zaroori. "
                   "Daftar ke taaza notification se mila lein.",
    "credit_method": "yearly", "annual_quota": Decimal("90"), "carry_forward": False,
    "max_per_application": Decimal("90"), "requires_certificate": True, "gender": "F",
}


def add(apps, schema_editor):
    LeaveType = apps.get_model("leaves", "LeaveType")
    if not LeaveType.objects.filter(code="MAT").exists() and not LeaveType.objects.filter(
            name=MATERNITY["name"]).exists():
        LeaveType.objects.create(**MATERNITY)


class Migration(migrations.Migration):
    dependencies = [("leaves", "0004_alter_leaveapplication_sanctioned_by")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
