"""Add Paternity Leave (male employees only). Editable from Leave Settings."""
from decimal import Decimal

from django.db import migrations

PATERNITY = {
    "code": "PAT", "name": "Paternity Leave", "color": "#0891b2", "order": 5,
    "description": "Sirf male employees, bachche ki paidaish par. Full pay, saal mein zyada se zyada 30 din, "
                   "hospital / birth ka saboot zaroori. Daftar ke taaza notification se mila lein.",
    "credit_method": "yearly", "annual_quota": Decimal("30"), "carry_forward": False,
    "max_per_application": Decimal("30"), "requires_certificate": True, "gender": "M",
}


def add(apps, schema_editor):
    LeaveType = apps.get_model("leaves", "LeaveType")
    if not LeaveType.objects.filter(code="PAT").exists() and not LeaveType.objects.filter(
            name=PATERNITY["name"]).exists():
        LeaveType.objects.create(**PATERNITY)


class Migration(migrations.Migration):
    dependencies = [("leaves", "0005_maternity_leave")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
