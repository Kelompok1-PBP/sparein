from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission
from rest_framework.response import Response

from core.permissions import is_contributor, is_member
from parts.selectors import visible_part_qs
from parts.serializers import (
    PartCreateSerializer,
    PartDetailSerializer,
    PartListSerializer,
)
from parts.views import LIMIT, _filters

# Token dulu biar visitor yang nulis dapet 401 (ada header WWW-Authenticate), session buat web.
# Dipasang per view, bukan global, biar status API modul lain ga berubah.
# Session tetap wajib CSRF, jadi ga ada csrf_exempt di sini.
AUTHENTICATION = [TokenAuthentication, SessionAuthentication]


class PartPagination(PageNumberPagination):
    page_size = LIMIT  # sama dengan halaman web


class IsContributorOrReadOnly(BasePermission):
    """Baca buat semua orang, tambah cuma Contributor dan Admin (sama kayak part_create)."""

    message = "Butuh akun Contributor."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_contributor(request.user)


def _context(request):
    return {"request": request, "show_price": is_member(request.user)}


def _detail(request, pk, status_code=status.HTTP_200_OK):
    # ambil ulang lewat selector biar anotasi dan auth filter harganya ikut
    part = visible_part_qs(request.user).get(pk=pk)
    return Response(PartDetailSerializer(part, context=_context(request)).data, status=status_code)


@api_view(["GET", "POST"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsContributorOrReadOnly])
def part_list_v1(request):
    """GET daftar suku cadang (filternya sama dengan web), POST tambah suku cadang."""
    if request.method == "POST":
        serializer = PartCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        part = serializer.save(created_by=request.user)
        return _detail(request, part.pk, status.HTTP_201_CREATED)

    filters = _filters(request, with_price=is_member(request.user))
    # Meta.ordering ga kepake di query GROUP BY (anotasi Count), jadi urutannya ditulis eksplisit
    parts = visible_part_qs(request.user, **filters).order_by("name", "pk")
    paginator = PartPagination()
    page = paginator.paginate_queryset(parts, request)
    data = PartListSerializer(page, many=True, context=_context(request)).data
    return paginator.get_paginated_response(data)


@api_view(["GET"])
@authentication_classes(AUTHENTICATION)
@permission_classes([AllowAny])
def part_detail_v1(request, slug):
    part = get_object_or_404(visible_part_qs(request.user), slug=slug)
    return Response(PartDetailSerializer(part, context=_context(request)).data)
