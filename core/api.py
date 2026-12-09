"""Endpoint akun untuk aplikasi mobile: daftar, cek akun, dan keluar."""

from django.contrib.auth.forms import UserCreationForm
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from core.permissions import is_admin, is_contributor

AUTHENTICATION = [TokenAuthentication, SessionAuthentication]


def role_of(user):
    if is_admin(user):
        return "admin"
    return "contributor" if is_contributor(user) else "member"


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    """Daftar akun baru, aturannya sama dengan halaman /register/ di web."""
    form = UserCreationForm(request.data)
    if not form.is_valid():
        return Response(
            {
                ("non_field_errors" if key == "__all__" else key): list(messages)
                for key, messages in form.errors.items()
            },
            status=400,
        )
    user = form.save()
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {"token": token.key, "username": user.username, "role": role_of(user)},
        status=201,
    )


@api_view(["GET"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticated])
def me(request):
    return Response({"username": request.user.username, "role": role_of(request.user)})


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def logout(request):
    """Hapus token supaya token lama tidak bisa dipakai lagi."""
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)
