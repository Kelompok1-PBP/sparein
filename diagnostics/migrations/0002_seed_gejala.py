"""Muat seed gejala dan penyebab ke database yang masih kosong.

PWS cuma menjalankan migrate saat deploy, jadi fixture seed_diagnostics.json
tidak pernah masuk ke production. Perangkat dicari lewat slug, bukan pk,
supaya aman walaupun urutan pk di server berbeda.
"""

import json
from pathlib import Path

from django.db import migrations

APP_DIR = Path(__file__).resolve().parent.parent
DIAGNOSTICS_FIXTURE = APP_DIR / "fixtures" / "seed_diagnostics.json"
DEVICES_FIXTURE = APP_DIR.parent / "devices" / "fixtures" / "seed_devices.json"


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def seed(apps, schema_editor):
    Device = apps.get_model("devices", "Device")
    Symptom = apps.get_model("diagnostics", "Symptom")
    Cause = apps.get_model("diagnostics", "Cause")

    device_slugs = {
        row["pk"]: row["fields"]["slug"]
        for row in _load(DEVICES_FIXTURE)
        if row["model"] == "devices.device"
    }
    rows = _load(DIAGNOSTICS_FIXTURE)

    def device_for(pk):
        slug = device_slugs.get(pk)
        return Device.objects.filter(slug=slug).first() if slug else None

    symptoms = {}
    for row in rows:
        if row["model"] != "diagnostics.symptom":
            continue
        fields = row["fields"]
        device = device_for(fields["device"])
        if device is None:
            continue
        symptom, _ = Symptom.objects.get_or_create(
            slug=fields["slug"],
            defaults={
                "device": device,
                "title": fields["title"],
                "description": fields["description"],
                "severity": fields["severity"],
            },
        )
        symptoms[row["pk"]] = symptom

    for row in rows:
        if row["model"] != "diagnostics.cause":
            continue
        fields = row["fields"]
        device = device_for(fields["device"])
        if device is None:
            continue
        cause, _ = Cause.objects.get_or_create(
            device=device,
            title=fields["title"],
            defaults={"note": fields["note"]},
        )
        linked = [symptoms[pk] for pk in fields["symptoms"] if pk in symptoms]
        if linked:
            cause.symptoms.add(*linked)


class Migration(migrations.Migration):
    dependencies = [
        ("diagnostics", "0001_initial"),
        ("devices", "0002_device"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
