from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from devices.selectors import get_device_or_404
from diagnostics.selectors import get_symptom_or_404, get_symptom_qs
from diagnostics.serializers import RankedCauseSerializer, SymptomSerializer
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
