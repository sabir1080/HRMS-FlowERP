from django.db import migrations


def forwards(apps, schema_editor):
    Branch = apps.get_model("core", "Branch")
    Branch.objects.update_or_create(name="Security Branch", defaults={"code": "SEC", "order": 6, "is_active": True})


class Migration(migrations.Migration):
    dependencies = [("core", "0006_police15_branches")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
