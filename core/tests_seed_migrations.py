import importlib
from unittest import mock

import requests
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

    def fake_get(self, url, timeout=None):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        if "/wikis/CATEGORY/" in url:
            response.json.return_value = {
                "guides": [
                    {"guideid": 11, "title": "Battery Replacement"},
                    {"guideid": 12, "title": "Battery Disconnection"},
                    {"guideid": 13, "title": "Screen Replacement"},
                    {"guideid": 14, "title": "Camera Replacement"},
                ]
            }
        else:
            guide_id = int(url.rstrip("/").rsplit("/", 1)[-1])
            response.json.return_value = {
                "guideid": guide_id,
                "title": f"Panduan {guide_id}",
                "difficulty": "Moderate",
                "time_required_max": 1800,
                "steps": [{"title": "Buka", "lines": [{"text_raw": "Lepas sekrup."}]}],
            }
        self.calls.append(url)
        return response

    def run_guides(self):
        with (
            mock.patch("requests.get", side_effect=self.fake_get),
            mock.patch("django.core.cache.cache.get", return_value=None),
        ):
            run("guides.migrations.0003_seed_ifixit_guides")

    def test_guides_are_fetched_from_ifixit_and_published(self):
        self.calls = []
        self.run_guides()
        guides = RepairGuide.objects.all()
        self.assertEqual(set(guides.values_list("ifixit_guideid", flat=True)), {11, 13, 14})
        self.assertFalse(guides.filter(published=False).exists())
        self.assertTrue(any("/wikis/CATEGORY/" in url for url in self.calls))

    def test_guides_run_twice_does_not_duplicate(self):
        self.calls = []
        self.run_guides()
        self.run_guides()
        self.assertEqual(RepairGuide.objects.count(), 3)

    def test_guides_stop_quietly_when_ifixit_is_down(self):
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            run("guides.migrations.0003_seed_ifixit_guides")
        self.assertFalse(RepairGuide.objects.exists())

    def test_guides_skip_empty_catalog(self):
        Device.objects.all().delete()
        with mock.patch("requests.get") as get:
            run("guides.migrations.0003_seed_ifixit_guides")
        get.assert_not_called()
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
