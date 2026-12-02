"""Common Sindh Govt pay heads. Amounts start at 0: set them from the latest notification (Payroll → Pay Heads)."""
from django.db import migrations

HEADS = [
    ("HRA", "House Rent Allowance", "allowance", "percent", True, 1),
    ("CA", "Conveyance Allowance", "allowance", "fixed", True, 2),
    ("MA", "Medical Allowance", "allowance", "fixed", True, 3),
    ("ARA", "Adhoc Relief Allowance", "allowance", "manual", True, 4),
    ("PRA", "Police Risk Allowance", "allowance", "fixed", True, 5),
    ("GPF", "GP Fund Subscription", "deduction", "fixed", False, 1),
    ("BF", "Benevolent Fund", "deduction", "fixed", False, 2),
    ("GI", "Group Insurance", "deduction", "fixed", False, 3),
    ("IT", "Income Tax", "deduction", "manual", False, 4),
]


def seed(apps, schema_editor):
    PayHead = apps.get_model("payroll", "PayHead")
    for code, name, kind, calc, prorate, order in HEADS:
        PayHead.objects.get_or_create(code=code, defaults={"name": name, "kind": kind, "calc": calc, "value": 0,
                                                           "prorate": prorate, "order": order})


class Migration(migrations.Migration):
    dependencies = [("payroll", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
