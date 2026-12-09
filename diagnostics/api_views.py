from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from devices.selectors import get_device_or_404
from diagnostics.selectors import (
    get_sessions_for_user,
    get_symptom_or_404,
    get_symptom_qs,
)
from diagnostics.serializers import (
    DiagnosisSessionSerializer,
    RankedCauseSerializer,
    SymptomSerializer,
)
from diagnostics.services import rank_causes


@api_view(["GET", "HEAD"])
def symptom_list(request):
    symptoms = get_symptom_qs(
        device=request.query_params.get("device", "").strip(),
        severity=request.query_params.get("severity", "").strip(),
    )
    serializer = SymptomSerializer(symptoms, many=True, context={"request": request})
    return Response(serializer.data)


@api_view(["GET", "HEAD"])
def symptom_detail(request, slug):
    symptom = get_symptom_or_404(slug)
    serializer = SymptomSerializer(symptom, context={"request": request})
    return Response(serializer.data)


@api_view(["GET", "HEAD"])
def diagnose(request):
    """Cuma ngitung ranking, ga nyimpen apa-apa."""
    slug = request.query_params.get("device", "").strip()
    if not slug:
        raise ValidationError({"device": "Parameter device wajib diisi."})
    device = get_device_or_404(slug)
    ticked = [int(v) for v in request.query_params.getlist("symptom") if v.isdigit()]
    results = rank_causes(device.pk, ticked)
    return Response(RankedCauseSerializer(results, many=True).data)


@api_view(["GET", "HEAD", "POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def diagnosis_session_list(request):
    """Riwayat dan simpan sesi. Pemiliknya selalu dari request.user."""
    if request.method in ("GET", "HEAD"):
        sessions = get_sessions_for_user(request.user)
        serializer = DiagnosisSessionSerializer(sessions, many=True, context={"request": request})
        return Response(serializer.data)

    serializer = DiagnosisSessionSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    serializer.save(user=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)
