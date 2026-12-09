from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token


class AuthApiTests(TestCase):
    def register(self, **data):
        payload = {"username": "baru", "password1": "kuat-sekali-123", "password2": "kuat-sekali-123"}
        payload.update(data)
        return self.client.post("/api/v1/auth/register/", payload, content_type="application/json")

    def test_register_creates_member_and_returns_token(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["username"], "baru")
        self.assertEqual(data["role"], "member")
        user = get_user_model().objects.get(username="baru")
        self.assertEqual(Token.objects.get(user=user).key, data["token"])

    def test_register_uses_web_form_validation(self):
        get_user_model().objects.create_user("baru", password="x-123456789")
        response = self.register(password2="beda-sekali-123")
        self.assertEqual(response.status_code, 400)
        errors = response.json()
        self.assertIn("username", errors)
        self.assertIn("password2", errors)

    def test_register_ignores_stale_token_header(self):
        response = self.client.post(
            "/api/v1/auth/register/",
            {"username": "lain", "password1": "kuat-sekali-123", "password2": "kuat-sekali-123"},
            content_type="application/json",
            HTTP_AUTHORIZATION="Token tidak-valid",
        )
        self.assertEqual(response.status_code, 201)

    def test_me_and_logout_with_token(self):
        token = self.register().json()["token"]
        auth = {"HTTP_AUTHORIZATION": f"Token {token}"}
        me = self.client.get("/api/v1/auth/me/", **auth)
        self.assertEqual(me.json(), {"username": "baru", "role": "member"})
        self.assertEqual(self.client.post("/api/v1/auth/logout/", **auth).status_code, 204)
        self.assertFalse(Token.objects.filter(key=token).exists())
        self.assertEqual(self.client.get("/api/v1/auth/me/", **auth).status_code, 401)

    def test_me_requires_login(self):
        self.assertIn(self.client.get("/api/v1/auth/me/").status_code, (401, 403))
