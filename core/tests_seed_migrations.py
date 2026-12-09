import importlib

from django.apps import apps as django_apps
from django.test import TestCase

from devices.models import Device, DeviceCategory
from guides.models import RepairGuide
from journal.models import CategoryImpactProfile
from parts.models import SparePart


def run(module_name):
    importlib.import_module(module_name).seed(django_apps, None)


class SeedMigrationTests(TestCase):
    """Seed yang jalan otomatis saat PWS menjalankan migrate."""

    def setUp(self):
        self.phone = DeviceCategory.objects.create(name="Phone")
        iphones = DeviceCategory.objects.create(name="Apple iPhone", parent=self.phone)
        for name in ["iPhone 11", "iPhone 12", "iPhone 14"]:
            Device.objects.create(name=name, category=iphones, brand="Apple")

    def test_guides_are_imported_published_and_only_once(self):
        run("guides.migrations.0003_seed_ifixit_guides")
        run("guides.migrations.0003_seed_ifixit_guides")
        guides = RepairGuide.objects.all()
        # Nintendo Switch tidak ada di katalog tes, jadi panduannya dilewati
        self.assertEqual(guides.count(), 5)
        self.assertFalse(guides.filter(published=False).exists())
        self.assertTrue(all(g.steps.exists() for g in guides))

    def test_guides_skip_empty_catalog(self):
        Device.objects.all().delete()
        run("guides.migrations.0003_seed_ifixit_guides")
        self.assertFalse(RepairGuide.objects.exists())

    def test_parts_snapshot_is_loaded_once(self):
        run("parts.migrations.0002_seed_snapshot")
        count = SparePart.objects.count()
        self.assertGreater(count, 0)
        run("parts.migrations.0002_seed_snapshot")
        self.assertEqual(SparePart.objects.count(), count)

    def test_parts_skip_empty_catalog(self):
        Device.objects.all().delete()
        run("parts.migrations.0002_seed_snapshot")
        self.assertFalse(SparePart.objects.exists())

    def test_impact_profiles_for_root_categories(self):
        run("journal.migrations.0003_seed_impact_profiles")
        profile = CategoryImpactProfile.objects.get(category=self.phone)
        self.assertEqual(profile.replacement_cost, 3_500_000)
        self.assertEqual(CategoryImpactProfile.objects.count(), 1)
