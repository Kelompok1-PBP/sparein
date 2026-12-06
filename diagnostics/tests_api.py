from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from devices.models import Device, DeviceCategory
from diagnostics.models import Cause, DiagnosisSession, Symptom


def make_device(name="iPhone 11"):
    category, _ = DeviceCategory.objects.get_or_create(name="Phone")
    return Device.objects.create(name=name, category=category, brand="Apple")


class DiagnosticsAPISetup(APITestCase):
    def setUp(self):
        self.device = make_device()
        self.panas = Symptom.objects.create(device=self.device, title="HP panas", severity="low")
        self.boros = Symptom.objects.create(device=self.device, title="Baterai boros")
        self.aus = Cause.objects.create(device=self.device, title="Baterai sudah aus", note="Umum")
        self.aus.symptoms.add(self.boros)
        self.list_url = reverse("diagnostics-api:symptom-list")
        self.diagnose_url = reverse("diagnostics-api:diagnose")


class SymptomAPITest(DiagnosticsAPISetup):
    def test_public_list(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([s["title"] for s in response.data], ["Baterai boros", "HP panas"])
        first = response.data[0]
        self.assertEqual(first["device"], self.device.slug)
        self.assertEqual(first["device_name"], "iPhone 11")
        self.assertEqual(first["severity_label"], "Sedang")

    def test_filter_by_device_and_severity(self):
        other = Symptom.objects.create(device=make_device("iPhone 12"), title="Speaker pecah")
        response = self.client.get(self.list_url, {"device": other.device.slug})
        self.assertEqual([s["title"] for s in response.data], ["Speaker pecah"])
        response = self.client.get(self.list_url, {"severity": "low"})
        self.assertEqual([s["title"] for s in response.data], ["HP panas"])

    def test_empty_filter_result_is_empty_list(self):
        response = self.client.get(self.list_url, {"device": "tidak-ada"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_public_detail(self):
        url = reverse("diagnostics-api:symptom-detail", args=[self.panas.slug])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.panas.pk)

    def test_missing_symptom(self):
        url = reverse("diagnostics-api:symptom-detail", args=["tidak-ada"])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_write_methods_are_rejected(self):
        detail_url = reverse("diagnostics-api:symptom-detail", args=[self.panas.slug])
        self.assertEqual(
            self.client.post(self.list_url, {}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(self.client.delete(detail_url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(Symptom.objects.count(), 2)


class DiagnoseAPITest(DiagnosticsAPISetup):
    def test_ranks_causes_from_ticked_symptoms(self):
        response = self.client.get(
            self.diagnose_url, {"device": self.device.slug, "symptom": [self.boros.pk]}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            [{"title": "Baterai sudah aus", "likelihood": "high",
              "likelihood_label": "Tinggi", "note": "Umum"}],
        )

    def test_without_symptom_is_empty_list(self):
        response = self.client.get(self.diagnose_url, {"device": self.device.slug})
        self.assertEqual(response.data, [])

    def test_drops_non_numeric_symptom_ids(self):
        response = self.client.get(
            self.diagnose_url, {"device": self.device.slug, "symptom": ["abc", self.boros.pk]}
        )
        self.assertEqual(len(response.data), 1)

    def test_requires_device(self):
        response = self.client.get(self.diagnose_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("device", response.data)

    def test_unknown_device(self):
        response = self.client.get(self.diagnose_url, {"device": "tidak-ada"})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_never_writes_a_session(self):
        self.client.get(self.diagnose_url, {"device": self.device.slug, "symptom": [self.boros.pk]})
        self.assertFalse(DiagnosisSession.objects.exists())

    def test_post_is_rejected(self):
        response = self.client.post(self.diagnose_url, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
