"""Muat snapshot Mock API (parts/data/parts_snapshot.json) saat migrate.

Sama dengan fallback sync_parts, tapi jalan otomatis supaya PWS yang cuma
menjalankan migrate tetap punya data suku cadang.
"""

from django.db import migrations


def seed(apps, schema_editor):
    # pakai model dan form asli karena upsert_parts memvalidasi lewat form
    from devices.models import Device
    from parts import mock_api

    if not Device.objects.exists():
        return  # database baru tanpa katalog, misalnya database tes
    try:
        mock_api.upsert_parts(mock_api.load_snapshot())
    except mock_api.SyncFailure:
        pass


class Migration(migrations.Migration):
    dependencies = [
        ("parts", "0001_initial"),
        ("devices", "0002_device"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
