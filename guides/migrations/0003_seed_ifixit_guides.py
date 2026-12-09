"""Muat panduan iFixit dari guides/data/seed_ifixit_guides.json.

Datanya diambil dari API iFixit lalu disimpan di repo, jadi PWS tidak perlu
akses internet saat migrate. Impor memakai import_guide yang sama dengan
perintah import_ifixit_guide, lalu panduan langsung diterbitkan.
"""

import json
from pathlib import Path

from django.db import migrations, transaction

SEED = Path(__file__).resolve().parent.parent / "data" / "seed_ifixit_guides.json"
AUTHOR = "sparein-ifixit"


def seed(apps, schema_editor):
    # pakai model asli karena import_guide butuh model dan helper aplikasinya
    from django.contrib.auth import get_user_model

    from devices.models import Device
    from guides.ifixit import ImportFailure, import_guide
    from guides.models import RepairGuide

    if not Device.objects.exists():
        return  # database baru tanpa katalog, misalnya database tes
    rows = json.loads(SEED.read_text(encoding="utf-8"))["guides"]
    User = get_user_model()
    author = User.objects.filter(username=AUTHOR).first()
    if author is None:
        author = User(username=AUTHOR, first_name="iFixit")
        author.set_unusable_password()
        author.save()
    for row in rows:
        data = row["guide"]
        device = Device.objects.filter(slug=row["device"]).first()
        if device is None or RepairGuide.objects.filter(
            ifixit_guideid=data["guideid"]
        ).exists():
            continue
        try:
            with transaction.atomic():
                guide = import_guide(data, device=device, author=author)
                guide.published = True
                guide.save(update_fields=["published"])
        except ImportFailure:
            continue


class Migration(migrations.Migration):
    dependencies = [
        ("guides", "0002_repairguide_source_author"),
        ("devices", "0002_device"),
        ("core", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
