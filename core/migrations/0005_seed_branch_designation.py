"""Starter branches and designations. Editable later from Settings → Master Data."""
from django.db import migrations

BRANCHES = [
    # name, code, order
    ("Admin", "ADM", 1),
    ("Operation", "OPS", 2),
    ("IT / Technical", "IT", 3),
    ("Accounts", "ACC", 4),
    ("Record", "REC", 5),
    ("Transport", "MT", 6),
]

DESIGNATIONS = [
    ("Incharge", 1),
    ("Deputy Incharge", 2),
    ("Supervisor", 3),
    ("Call Operator", 4),
    ("Dispatcher", 5),
    ("Clerk", 6),
    ("Driver", 7),
    ("Patrol Officer", 8),
]


def seed(apps, schema_editor):
    Branch = apps.get_model("core", "Branch")
    Designation = apps.get_model("core", "Designation")
    for name, code, order in BRANCHES:
        Branch.objects.get_or_create(name=name, defaults={"code": code, "order": order})
    for name, order in DESIGNATIONS:
        Designation.objects.get_or_create(name=name, defaults={"order": order})


class Migration(migrations.Migration):
    dependencies = [("core", "0004_branch_designation")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
