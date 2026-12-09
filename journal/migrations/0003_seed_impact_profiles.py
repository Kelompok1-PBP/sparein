"""Isi profil dampak kategori induk, sama dengan perintah seed_impact_profiles."""

from django.db import migrations

RULES = [
    ("laptop", "1.30", 14_000_000),
    ("tablet", "0.50", 4_000_000),
    ("console", "0.40", 4_500_000),
    ("phone", "0.20", 3_500_000),
]


def seed(apps, schema_editor):
    DeviceCategory = apps.get_model("devices", "DeviceCategory")
    CategoryImpactProfile = apps.get_model("journal", "CategoryImpactProfile")
    for category in DeviceCategory.objects.filter(parent__isnull=True):
        name = category.name.lower()
        for keyword, mass, cost in RULES:
            if keyword in name:
                CategoryImpactProfile.objects.get_or_create(
                    category=category,
                    defaults={"avg_mass_kg": mass, "replacement_cost": cost},
                )
                break


class Migration(migrations.Migration):
    dependencies = [
        ("journal", "0002_categoryimpactprofile_impactestimate"),
        ("devices", "0002_device"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
