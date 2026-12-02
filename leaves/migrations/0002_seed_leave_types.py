"""
Default leave types (Sindh Government leave rules, commonly applied).
Verify against the latest notification of your office. Everything is editable
from Leave Settings.
"""
from decimal import Decimal

from django.db import migrations

TYPES = [
    {"code": "CL", "name": "Casual Leave", "color": "#2563eb", "order": 1,
     "description": "Saalana 20 din, saal ke aakhir mein lapse. Ek dafa mein max 10 din.",
     "credit_method": "yearly", "annual_quota": Decimal("20"), "carry_forward": False,
     "max_per_application": Decimal("10"), "allow_half_day": True},
    {"code": "EL", "name": "Earned Leave", "color": "#059669", "order": 2,
     "description": "Leave on full pay: 4 din har mahine ki duty par, jama hoti rehti hai.",
     "credit_method": "monthly", "monthly_rate": Decimal("4"), "carry_forward": True,
     "max_per_application": Decimal("120")},
    {"code": "ML", "name": "Medical Leave", "color": "#dc2626", "order": 3,
     "description": "Saalana 20 din (half pay account se), jama hoti hai. Medical certificate zaroori.",
     "credit_method": "yearly", "annual_quota": Decimal("20"), "carry_forward": True,
     "requires_certificate": True},
]


def seed(apps, schema_editor):
    LeaveType = apps.get_model("leaves", "LeaveType")
    for t in TYPES:
        LeaveType.objects.get_or_create(code=t["code"], defaults=t)
    # The Leave module was a "planned" switch until now; turn it on at install.
    FeatureFlag = apps.get_model("core", "FeatureFlag")
    FeatureFlag.objects.update_or_create(key="leave", defaults={
        "name": "Leave Management", "group": "module", "enabled": True,
        "description": "CL, EL, Medical leave: record, balance, leave card, year-end closing."})


class Migration(migrations.Migration):
    dependencies = [("leaves", "0001_initial"), ("core", "0002_seed_master_data")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
