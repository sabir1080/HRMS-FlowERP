"""Replace the starter branches with Police-15's actual branches.

Admin / Operation are renamed (so employees already linked stay linked); the other
old starter branches are removed if unused, otherwise only made inactive.
"""
from django.db import migrations

BRANCHES = [
    # name, code, order, old name to rename from
    ("Admin Branch", "ADM", 1, "Admin"),
    ("Operation Branch", "OPS", 2, "Operation"),
    ("Reader Branch", "RDR", 3, None),
    ("Training Branch", "TRG", 4, None),
    ("Deployment Branch", "DEP", 5, None),
]
OLD_STARTERS = ["IT / Technical", "Accounts", "Record", "Transport"]


def forwards(apps, schema_editor):
    Branch = apps.get_model("core", "Branch")
    for name, code, order, old in BRANCHES:
        obj = Branch.objects.filter(name=name).first()
        if obj is None and old:
            obj = Branch.objects.filter(name=old).first()
        if obj is None:
            obj = Branch(name=name)
        obj.name, obj.code, obj.order, obj.is_active = name, code, order, True
        obj.save()
    for b in Branch.objects.filter(name__in=OLD_STARTERS):
        if b.employees.exists():
            b.is_active = False
            b.save(update_fields=["is_active"])
        else:
            b.delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0005_seed_branch_designation"), ("employees", "0002_employee_branch_designation")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
