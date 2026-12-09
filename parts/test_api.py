from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from core.models import UserProfile
from devices.models import Device, DeviceCategory
from parts.models import SparePart
from parts.tests import make_part, make_user

SHOP = {
    "vendor_name": "Toko Contoh",
    "city": "Depok",
    "price": 185000,
    "url": "https://toko.example/baterai",
    "contact": "",
}

LIST_FIELDS = {
    "id", "name", "slug", "part_number", "category", "category_label", "image_url", "source_count",
}


class ApiV1ReadTests(APITestCase):
    def setUp(self):
        cat = DeviceCategory.objects.create(name="Phone")
        self.iphone = Device.objects.create(name="iPhone 11", category=cat, brand="Apple")
        make_part("Baterai iPhone 11", self.iphone, prices=[320000, 185000], part_number="BAT-IP11")
        make_part("Layar iPhone 11", self.iphone, category="screen", prices=[900000])
        make_part("Kabel USB-C", category="cable")
        self.list_url = reverse("parts:api-v1-list")

    def detail_url(self, slug):
        return reverse("parts:api-v1-detail", args=[slug])

    def results(self, **params):
        resp = self.client.get(self.list_url, params)
        self.assertEqual(resp.status_code, 200)
        return resp.json()["results"]

    def names(self, **params):
        return [r["name"] for r in self.results(**params)]

    def item(self, slug):
        return next(r for r in self.results() if r["slug"] == slug)

    def test_list_is_paginated_with_contract_fields(self):
        data = self.client.get(self.list_url).json()
        self.assertEqual(set(data), {"count", "next", "previous", "results"})
        self.assertEqual(data["count"], 3)
        battery = next(r for r in data["results"] if r["slug"] == "baterai-iphone-11")
        self.assertEqual(set(battery), LIST_FIELDS)
        self.assertEqual(battery["category_label"], "Baterai")
        self.assertEqual(battery["part_number"], "BAT-IP11")
        self.assertEqual(battery["source_count"], 2)

    def test_visitor_list_has_no_price_keys(self):
        resp = self.client.get(self.list_url)
        self.assertNotContains(resp, "lowest_price")
        self.assertNotContains(resp, "185000")

    def test_member_list_has_price_range(self):
        self.client.force_authenticate(make_user("m"))
        battery = self.item("baterai-iphone-11")
        self.assertEqual((battery["lowest_price"], battery["highest_price"]), (185000, 320000))
        self.assertIsNone(self.item("kabel-usb-c")["lowest_price"])

    def test_list_sorted_by_name(self):
        self.assertEqual(self.names(), ["Baterai iPhone 11", "Kabel USB-C", "Layar iPhone 11"])

    def test_filters_match_web(self):
        self.assertEqual(self.names(q="bat-ip11"), ["Baterai iPhone 11"])
        self.assertEqual(self.names(category="screen"), ["Layar iPhone 11"])
        self.assertEqual(self.names(device="iphone-11", category="cable"), [])
        self.assertEqual(len(self.results(category="ngawur")), 3)

    def test_max_price_only_for_member(self):
        self.assertEqual(len(self.results(max_price="200000")), 3)
        self.client.force_authenticate(make_user("m"))
        self.assertEqual(self.names(max_price="200000"), ["Baterai iPhone 11"])

    def test_list_query_count_does_not_grow_with_parts(self):
        self.client.force_authenticate(make_user("m"))
        with CaptureQueriesContext(connection) as before:
            self.results()
        make_part("Baterai iPhone 12", self.iphone, prices=[200000])
        with CaptureQueriesContext(connection) as after:
            self.results()
        self.assertEqual(len(before), len(after))

    def test_visitor_detail_hides_price_and_contact(self):
        resp = self.client.get(self.detail_url("baterai-iphone-11"))
        data = resp.json()
        self.assertEqual(
            data["compatibilities"],
            [{"device_slug": "iphone-11", "device_name": "iPhone 11", "note": ""}],
        )
        self.assertEqual(set(data["sources"][0]), {"vendor_name", "city", "url", "last_checked"})
        self.assertNotIn("lowest_price", data)
        self.assertNotContains(resp, "0812-0000-")
        self.assertNotContains(resp, "185000")

    def test_member_detail_sources_sorted_by_price(self):
        self.client.force_authenticate(make_user("m"))
        data = self.client.get(self.detail_url("baterai-iphone-11")).json()
        cheapest = data["sources"][0]
        self.assertEqual([s["price"] for s in data["sources"]], [185000, 320000])
        self.assertEqual((cheapest["currency"], cheapest["contact"]), ("IDR", "0812-0000-0001"))
        self.assertEqual(cheapest["last_checked"], timezone.localdate().isoformat())
        self.assertEqual(data["description"], "")

    def test_missing_slug_is_404(self):
        self.assertEqual(self.client.get(self.detail_url("tidak-ada")).status_code, 404)

    def test_old_endpoint_untouched(self):
        resp = self.client.get(reverse("parts:api"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["limit"], 60)

    def test_bad_token_gets_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token ngawur")
        self.assertEqual(self.client.get(self.list_url).status_code, 401)


class ApiV1CreateTests(APITestCase):
    def setUp(self):
        cat = DeviceCategory.objects.create(name="Phone")
        self.a52 = Device.objects.create(name="Galaxy A52", category=cat, brand="Samsung")
        self.a72 = Device.objects.create(name="Galaxy A72", category=cat, brand="Samsung")
        self.contributor = make_user("c", UserProfile.Role.CONTRIBUTOR)
        self.url = reverse("parts:api-v1-list")

    def payload(self, **changes):
        return {
            "name": "Baterai Galaxy A52",
            "part_number": "EB-BG781ABY",
            "category": "battery",
            "description": "",
            "image_url": "",
            "compatibilities": [{"device": "galaxy-a52", "note": "Cuma versi global"}],
            "sources": [SHOP],
            **changes,
        }

    def post(self, user=None, **changes):
        if user:
            self.client.force_authenticate(user)
        return self.client.post(self.url, self.payload(**changes), format="json")

    def test_visitor_gets_401(self):
        self.assertEqual(self.post().status_code, 401)
        self.assertFalse(SparePart.objects.exists())

    def test_member_gets_403(self):
        resp = self.post(make_user("m"))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["detail"], "Butuh akun Contributor.")
        self.assertFalse(SparePart.objects.exists())

    def test_contributor_creates_part_with_device_and_source(self):
        resp = self.post(self.contributor)
        self.assertEqual(resp.status_code, 201)
        part = SparePart.objects.get()
        self.assertEqual(part.created_by, self.contributor)
        self.assertEqual(part.compatibilities.get().note, "Cuma versi global")
        source = part.sources.get()
        self.assertEqual(
            (source.price, source.currency, source.last_checked),
            (185000, "IDR", timezone.localdate()),
        )
        data = resp.json()
        self.assertEqual(data["slug"], "baterai-galaxy-a52")
        self.assertEqual(data["compatibilities"][0]["device_slug"], "galaxy-a52")
        self.assertEqual((data["sources"][0]["price"], data["lowest_price"]), (185000, 185000))

    def test_admin_creates_part_without_source(self):
        payload = self.payload()
        del payload["sources"]
        self.client.force_authenticate(make_user("a", UserProfile.Role.ADMIN))
        resp = self.client.post(self.url, payload, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["sources"], [])

    def test_token_login_then_create(self):
        resp = self.client.post(
            reverse("api-token"), {"username": "c", "password": "x"}, format="json"
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {resp.json()['token']}")
        self.assertEqual(self.client.post(self.url, self.payload(), format="json").status_code, 201)
        self.assertEqual(SparePart.objects.get().created_by, self.contributor)

    def test_wrong_password_gets_no_token(self):
        resp = self.client.post(
            reverse("api-token"), {"username": "c", "password": "salah"}, format="json"
        )
        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("token", resp.json())

    def test_session_post_without_csrf_rejected(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.contributor)
        resp = client.post(self.url, self.payload(), format="json")
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(SparePart.objects.exists())

    def test_invalid_input_gets_400_per_field(self):
        self.client.force_authenticate(self.contributor)
        cases = [
            ({"name": "   "}, "name"),
            ({"name": "<b></b>"}, "name"),
            ({"category": "ngawur"}, "category"),
            ({"compatibilities": []}, "compatibilities"),
            ({"compatibilities": [{"device": "tidak-ada"}]}, "compatibilities"),
            ({"compatibilities": [{"device": "galaxy-a52"}, {"device": "galaxy-a52"}]},
             "compatibilities"),
            ({"sources": [{**SHOP, "vendor_name": ""}]}, "sources"),
            ({"sources": [{**SHOP, "price": "mahal"}]}, "sources"),
        ]
        for changes, field in cases:
            with self.subTest(changes=changes):
                resp = self.client.post(self.url, self.payload(**changes), format="json")
                self.assertEqual(resp.status_code, 400)
                self.assertIn(field, resp.json())
        self.assertFalse(SparePart.objects.exists())

    def test_source_rules_match_web_form(self):
        shop = {**SHOP, "url": "http://toko.example/baterai", "price": 0}
        resp = self.post(self.contributor, sources=[shop])
        self.assertEqual(resp.status_code, 400)
        # DRF 3.18 ngirim error baris bersarang sebagai dict berkunci indeks baris
        errors = resp.json()["sources"]["0"]
        self.assertEqual(errors["url"], ["Link toko harus pakai https://."])
        self.assertEqual(errors["price"], ["Harga minimal Rp 1."])

    def test_html_tags_are_stripped(self):
        resp = self.post(
            self.contributor,
            name="<script>x</script>Baterai A52",
            description="<b>Original</b>",
            compatibilities=[{"device": "galaxy-a72", "note": "<i>global</i>"}],
        )
        self.assertEqual(resp.status_code, 201)
        part = SparePart.objects.get()
        self.assertEqual((part.name, part.description), ("xBaterai A52", "Original"))
        self.assertEqual(part.compatibilities.get().note, "global")
