from django.db import transaction
from django.utils.html import strip_tags
from rest_framework import serializers

from devices.selectors import get_device_qs
from parts.forms import MAX_PRICE, https_only
from parts.models import PartCompatibility, PartSource, SparePart
from parts.selectors import get_sources_for

PRICE_FIELDS = ("lowest_price", "highest_price")
# batasnya sama dengan formset di parts/forms.py
MAX_DEVICES = 20
MAX_SOURCES = 30


def _clean(value, *, required=False):
    """Buang tag HTML dari input teks, isian wajib yang jadi kosong ditolak."""
    value = strip_tags(value).strip()
    if required and not value:
        raise serializers.ValidationError("Isian ini tidak boleh kosong.")
    return value


class CompatibilitySerializer(serializers.ModelSerializer):
    device_slug = serializers.CharField(source="device.slug", read_only=True)
    device_name = serializers.CharField(source="device.name", read_only=True)

    class Meta:
        model = PartCompatibility
        fields = ["device_slug", "device_name", "note"]


class PartListSerializer(serializers.ModelSerializer):
    """Item /api/v1/parts/, objeknya harus dari visible_part_qs biar anotasinya ada.

    Kunci harga dibuang buat visitor (bukan diisi null), sama kayak /api/parts/
    """

    category_label = serializers.CharField(source="get_category_display", read_only=True)
    source_count = serializers.IntegerField(read_only=True)
    lowest_price = serializers.IntegerField(read_only=True, allow_null=True)
    highest_price = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = SparePart
        fields = [
            "id", "name", "slug", "part_number", "category", "category_label",
            "image_url", "source_count", "lowest_price", "highest_price",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.context.get("show_price"):
            for name in PRICE_FIELDS:
                self.fields.pop(name, None)


class PartDetailSerializer(PartListSerializer):
    """Detail /api/v1/parts/<slug>/, toko diambil lewat selector biar auth filter-nya sama."""

    compatibilities = serializers.SerializerMethodField()
    sources = serializers.SerializerMethodField()

    class Meta(PartListSerializer.Meta):
        fields = [*PartListSerializer.Meta.fields, "description", "compatibilities", "sources"]

    def get_compatibilities(self, part):
        rows = part.compatibilities.select_related("device").order_by("device__name")
        return CompatibilitySerializer(rows, many=True).data

    def get_sources(self, part):
        return list(get_sources_for(part, self.context["request"].user))


class CompatibilityInputSerializer(serializers.Serializer):
    device = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=get_device_qs(),
        error_messages={"does_not_exist": "Perangkat tidak ditemukan."},
    )
    note = serializers.CharField(max_length=200, allow_blank=True, default="")

    def validate_note(self, value):
        return _clean(value)


class SourceInputSerializer(serializers.ModelSerializer):
    price = serializers.IntegerField(
        min_value=1, max_value=MAX_PRICE, error_messages={"min_value": "Harga minimal Rp 1."}
    )
    url = serializers.URLField(max_length=200, validators=[https_only])

    class Meta:
        model = PartSource
        fields = ["vendor_name", "city", "price", "url", "contact"]

    def validate_vendor_name(self, value):
        return _clean(value, required=True)

    def validate_city(self, value):
        return _clean(value, required=True)

    def validate_contact(self, value):
        return _clean(value)


class PartCreateSerializer(serializers.ModelSerializer):
    """Input POST /api/v1/parts/, aturannya sama dengan form web (SparePartForm + formset)."""

    compatibilities = CompatibilityInputSerializer(many=True)
    sources = SourceInputSerializer(many=True, required=False)

    class Meta:
        model = SparePart
        fields = [
            "name", "part_number", "category", "description", "image_url",
            "compatibilities", "sources",
        ]

    def validate_name(self, value):
        return _clean(value, required=True)

    def validate_part_number(self, value):
        return _clean(value)

    def validate_description(self, value):
        return _clean(value)

    def validate_compatibilities(self, rows):
        if not rows:
            raise serializers.ValidationError("Pilih minimal satu perangkat.")
        if len(rows) > MAX_DEVICES:
            raise serializers.ValidationError(f"Maksimal {MAX_DEVICES} perangkat.")
        devices = [row["device"] for row in rows]
        if len(set(devices)) != len(devices):
            raise serializers.ValidationError("Ada perangkat yang dipilih lebih dari sekali.")
        return rows

    def validate_sources(self, rows):
        if len(rows) > MAX_SOURCES:
            raise serializers.ValidationError(f"Maksimal {MAX_SOURCES} toko.")
        return rows

    @transaction.atomic
    def create(self, validated_data):
        # created_by datang dari serializer.save(created_by=request.user) di view
        compatibilities = validated_data.pop("compatibilities")
        sources = validated_data.pop("sources", [])
        part = SparePart.objects.create(**validated_data)
        PartCompatibility.objects.bulk_create(
            PartCompatibility(part=part, **row) for row in compatibilities
        )
        # last_checked ikut default model (hari ini), sama kayak toko yang diisi lewat web
        PartSource.objects.bulk_create(PartSource(part=part, **row) for row in sources)
        return part
