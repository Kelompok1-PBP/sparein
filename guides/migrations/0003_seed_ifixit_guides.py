"""Ambil panduan langsung dari iFixit saat migrate.

PWS cuma menjalankan migrate, jadi seed panduan dipasang di sini. Untuk tiap
perangkat populer yang ada di katalog, daftar panduan dicari lewat kategori
iFixit, lalu panduan penggantian (Replacement) diimpor lewat import_guide,
sama seperti perintah import_ifixit_guide, dan langsung diterbitkan.
Kalau iFixit tidak bisa diakses, seed berhenti tanpa menggagalkan migrate.
"""

from urllib.parse import quote

import requests
from django.db import migrations, transaction

AUTHOR = "sparein-ifixit"
DEVICES = ["iphone-11", "iphone-12", "iphone-13", "iphone-14", "nintendo-switch"]
PER_DEVICE = 2
CATEGORY_URL = "https://www.ifixit.com/api/2.0/wikis/CATEGORY/{}"


def category_guide_ids(name):
    response = requests.get(CATEGORY_URL.format(quote(name)), timeout=20)
    response.raise_for_status()
    guides = response.json().get("guides") or []
    return [
        g["guideid"]
        for g in guides
        if isinstance(g.get("guideid"), int)
        and "replacement" in str(g.get("title", "")).lower()
    ]


def seed(apps, schema_editor):
    # pakai model asli karena import_guide butuh model dan helper aplikasinya
    from django.contrib.auth import get_user_model

    from devices.models import Device
    from guides.ifixit import ImportFailure, fetch_guide, import_guide
    from guides.models import RepairGuide

    devices = list(Device.objects.filter(slug__in=DEVICES))
    if not devices:
        return  # database baru tanpa katalog, misalnya database tes
    User = get_user_model()
    author = User.objects.filter(username=AUTHOR).first()
    for device in devices:
        try:
            candidates = category_guide_ids(device.name)
        except (requests.RequestException, ValueError):
            return  # iFixit tidak bisa diakses, coba lagi di deploy berikutnya
        imported = RepairGuide.objects.filter(device=device, author__username=AUTHOR).count()
        for guide_id in candidates:
            if imported >= PER_DEVICE:
                break
            if RepairGuide.objects.filter(ifixit_guideid=guide_id).exists():
                continue
            if author is None:
                author = User(username=AUTHOR, first_name="iFixit")
                author.set_unusable_password()
                author.save()
            try:
                data = fetch_guide(guide_id)
                with transaction.atomic():
                    guide = import_guide(data, device=device, author=author)
                    guide.published = True
                    guide.save(update_fields=["published"])
                imported += 1
            except ImportFailure:
                continue


class Migration(migrations.Migration):
    dependencies = [
        ("guides", "0002_repairguide_source_author"),
        ("devices", "0002_device"),
        ("core", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
