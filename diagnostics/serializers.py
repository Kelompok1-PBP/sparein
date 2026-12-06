from rest_framework import serializers

from devices.models import Device
from diagnostics.models import DiagnosisResult, DiagnosisSession, Symptom
from diagnostics.services import save_session


class SymptomSerializer(serializers.ModelSerializer):
    device = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    device_name = serializers.CharField(source="device.name", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)

    class Meta:
        model = Symptom
        fields = [
            "id", "title", "slug", "description", "severity", "severity_label",
            "device", "device_name",
        ]


class RankedCauseSerializer(serializers.Serializer):
    """Hasil rank_causes, bukan model karena ga disimpan."""

    title = serializers.CharField(source="cause.title")
    likelihood = serializers.CharField()
    likelihood_label = serializers.CharField()
    note = serializers.CharField(allow_blank=True)


class DiagnosisResultSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="cause.title", read_only=True)
    likelihood_label = serializers.CharField(source="get_likelihood_display", read_only=True)

    class Meta:
        model = DiagnosisResult
        fields = ["title", "likelihood", "likelihood_label", "note"]


class DiagnosisSessionSerializer(serializers.ModelSerializer):
    device = serializers.SlugRelatedField(slug_field="slug", queryset=Device.objects.all())
    device_name = serializers.CharField(source="device.name", read_only=True)
    symptoms = serializers.PrimaryKeyRelatedField(many=True, queryset=Symptom.objects.all())
    results = DiagnosisResultSerializer(many=True, read_only=True)

    class Meta:
        model = DiagnosisSession
        fields = ["id", "device", "device_name", "symptoms", "results", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_symptoms(self, value):
        if not value:
            raise serializers.ValidationError("Pilih minimal satu gejala.")
        return value

    def validate(self, attrs):
        device = attrs["device"]
        if any(symptom.device_id != device.pk for symptom in attrs["symptoms"]):
            raise serializers.ValidationError(
                {"symptoms": "Semua gejala harus milik perangkat yang dipilih."}
            )
        return attrs

    def create(self, validated_data):
        # ranking dihitung ulang di server biar klien ga bisa ngirim hasil sendiri
        return save_session(
            validated_data["user"],
            validated_data["device"],
            [symptom.pk for symptom in validated_data["symptoms"]],
        )
