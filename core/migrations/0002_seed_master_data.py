"""Initial master data. Everything here is editable later from Settings → Master Data."""
from datetime import time

from django.db import migrations

RANKS = [
    # name, short, bps, order
    ("Deputy Superintendent of Police", "DSP", 17, 1),
    ("Inspector", "Insp", 16, 2),
    ("Sub-Inspector", "SI", 14, 3),
    ("Assistant Sub-Inspector", "ASI", 11, 4),
    ("Head Constable", "HC", 9, 5),
    ("Constable", "PC", 7, 6),
    ("Driver Constable", "DPC", 7, 7),
    ("Lady Constable", "LPC", 7, 8),
    ("Ministerial / Civilian Staff", "Staff", None, 9),
]

SHIFTS = [
    # name, code, start, end, color, order
    ("Morning", "M", time(6, 0), time(14, 0), "#2563eb", 1),
    ("Evening", "E", time(14, 0), time(22, 0), "#d97706", 2),
    ("Night", "N", time(22, 0), time(6, 0), "#4f46e5", 3),
    ("General", "G", time(9, 0), time(17, 0), "#059669", 4),
]


def seed(apps, schema_editor):
    Rank = apps.get_model("core", "Rank")
    Shift = apps.get_model("core", "Shift")
    SiteSetting = apps.get_model("core", "SiteSetting")
    for name, short, bps, order in RANKS:
        Rank.objects.get_or_create(name=name, defaults={"short_name": short, "bps": bps, "order": order})
    for name, code, start, end, color, order in SHIFTS:
        Shift.objects.get_or_create(name=name, defaults={"code": code, "start_time": start, "end_time": end,
                                                         "color": color, "order": order})
    SiteSetting.objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
