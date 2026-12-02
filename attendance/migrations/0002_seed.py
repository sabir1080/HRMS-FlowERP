from django.db import migrations


def seed(apps, schema_editor):
    RotationPattern = apps.get_model("attendance", "RotationPattern")
    RotationPattern.objects.get_or_create(name="Haftawar rotation (M → E → N)", defaults={
        "sequence": "M*6, O, E*6, O, N*6, O",
        "description": "6 din Morning, 1 rest, 6 din Evening, 1 rest, 6 din Night, 1 rest. 21 din ka cycle."})
    RotationPattern.objects.get_or_create(name="Fixed General (Sunday off)", defaults={
        "sequence": "G*6, O", "description": "Office staff: 6 din General shift, 7wan din chhutti."})
    # These modules were "planned" switches until now; turn them on at install.
    FeatureFlag = apps.get_model("core", "FeatureFlag")
    for key, name in [("attendance", "Attendance"), ("roster", "Duty Roster")]:
        FeatureFlag.objects.update_or_create(key=key, defaults={"name": name, "group": "module", "enabled": True})
    FeatureFlag.objects.update_or_create(key="leave_approval", defaults={
        "name": "Online leave approval", "group": "feature", "enabled": True})


class Migration(migrations.Migration):
    dependencies = [("attendance", "0001_initial"), ("core", "0003_shift_min_strength")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
