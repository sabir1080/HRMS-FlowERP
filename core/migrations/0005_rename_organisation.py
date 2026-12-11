from django.db import migrations

OLD_NAMES = {"Police-15", "Police 15", "Police15"}
OLD_FOOTER = "Computer generated report — Police-15 HRMS"


def forwards(apps, schema_editor):
    SiteSetting = apps.get_model("core", "SiteSetting")
    for s in SiteSetting.objects.all():
        changed = []
        if s.org_name.strip() in OLD_NAMES:
            s.org_name = "Police-15, Calling Center"
            changed.append("org_name")
        if not s.district.strip():
            s.district = "Airport, Karachi"
            changed.append("district")
        if s.report_footer.strip() == OLD_FOOTER:
            s.report_footer = "Computer generated report — HRMS, Police-15, Calling Center, Airport, Karachi"
            changed.append("report_footer")
        if changed:
            s.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("core", "0004_alter_rank_sanctioned_strength_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
