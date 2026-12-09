from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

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


class DiagnosisSessionAPITest(DiagnosticsAPISetup):
    def setUp(self):
        super().setUp()
        self.member = User.objects.create_user("member", password="Sparein!2026")
        self.other = User.objects.create_user("other", password="Sparein!2026")
        self.url = reverse("diagnostics-api:diagnosis-session-list")
        self.payload = {"device": self.device.slug, "symptoms": [self.boros.pk]}

    def test_guest_cannot_read_or_save(self):
        # 403 kalau cuma SessionAuthentication, 401 kalau TokenAuthentication udah dipasang
        guest_codes = (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        self.assertIn(self.client.get(self.url).status_code, guest_codes)
        self.assertIn(self.client.post(self.url, self.payload, format="json").status_code, guest_codes)
        self.assertFalse(DiagnosisSession.objects.exists())

    def test_member_saves_session_with_server_ranking(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        session = DiagnosisSession.objects.get()
        self.assertEqual(session.user, self.member)
        self.assertEqual(response.data["id"], session.pk)
        self.assertEqual(response.data["symptoms"], [self.boros.pk])
        self.assertEqual(
            response.data["results"],
            [{"title": "Baterai sudah aus", "likelihood": "high",
              "likelihood_label": "Tinggi", "note": "Umum"}],
        )

    def test_owner_comes_from_request_user(self):
        self.client.force_authenticate(user=self.member)
        self.client.post(self.url, {**self.payload, "user": self.other.pk}, format="json")
        self.assertEqual(DiagnosisSession.objects.get().user, self.member)

    def test_validation(self):
        foreign = Symptom.objects.create(device=make_device("iPhone 12"), title="Asing")
        self.client.force_authenticate(user=self.member)
        for changes, field in [
            ({"symptoms": []}, "symptoms"),
            ({"symptoms": [foreign.pk]}, "symptoms"),
            ({"symptoms": [9999]}, "symptoms"),
            ({"device": "tidak-ada"}, "device"),
        ]:
            response = self.client.post(self.url, {**self.payload, **changes}, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn(field, response.data)
        self.assertFalse(DiagnosisSession.objects.exists())

    def test_history_only_shows_own_sessions(self):
        for user in (self.member, self.other):
            self.client.force_authenticate(user=user)
            self.client.post(self.url, self.payload, format="json")
        self.client.force_authenticate(user=self.member)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["device_name"], "iPhone 11")

    def test_session_post_without_csrf_token_is_rejected(self):
        client = APIClient(enforce_csrf_checks=True)
        client.login(username="member", password="Sparein!2026")
        response = client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(DiagnosisSession.objects.exists())


class DiagnosisSessionTokenTests(APITestCase):
    """Aplikasi mobile menyimpan dan membaca riwayat lewat token DRF."""

    def setUp(self):
        from rest_framework.authtoken.models import Token

        category = DeviceCategory.objects.create(name="Phone")
        self.device = Device.objects.create(name="iPhone 11", category=category, brand="Apple")
        self.symptom = Symptom.objects.create(device=self.device, title="Baterai boros")
        user = User.objects.create_user("mobile", password="Sparein!2026")
        self.token = Token.objects.create(user=user).key
        self.url = reverse("diagnostics-api:diagnosis-session-list")

    def test_token_saves_and_lists_sessions(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token}")
        payload = {"device": self.device.slug, "symptoms": [self.symptom.pk]}
        self.assertEqual(self.client.post(self.url, payload, format="json").status_code, 201)
        data = self.client.get(self.url).json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["device"], self.device.slug)

    def test_wrong_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token salah")
        self.assertEqual(self.client.get(self.url).status_code, 401)
