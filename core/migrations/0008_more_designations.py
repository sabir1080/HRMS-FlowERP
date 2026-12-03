"""Police-15 designations list (orderly, sweeper, generator operator, electrician ...)."""
from django.db import migrations

DESIGNATIONS = [
    ("Incharge", 1),
    ("Deputy Incharge", 2),
    ("Supervisor", 3),
    ("Operator", 4),
    ("Call Operator", 5),
    ("Computer Operator", 6),
    ("Wireless Operator", 7),
    ("Dispatcher", 8),
    ("Patrol Officer", 9),
    ("Clerk", 10),
    ("Driver", 11),
    ("Generator Operator", 12),
    ("Electrician", 13),
    ("Ardali (Orderly)", 14),
    ("Naib Qasid", 15),
    ("Cook", 16),
    ("Khakroob (Sweeper)", 17),
]


def forwards(apps, schema_editor):
    Designation = apps.get_model("core", "Designation")
    for name, order in DESIGNATIONS:
        Designation.objects.update_or_create(name=name, defaults={"order": order, "is_active": True})


class Migration(migrations.Migration):
    dependencies = [("core", "0007_security_branch")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
