from datetime import date

from rest_framework import mixins, viewsets
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response

from devices.selectors import get_device_qs
from guides.selectors import visible_guides

from .forms import RepairLogForm
from .models import RepairLog
from .permissions import can_use_journal
from .selectors import logs_for, site_impact_totals, status_counts, user_impact_summary
from .serializers import RepairLogSerializer
from .views import PAGE_SIZE, serialize_summary

Status = RepairLog.Status


class IsJournalMember(BasePermission):
    """Sama dengan gerbang di views.py: hanya member yang boleh membuka jurnal."""

    def has_permission(self, request, view):
        return can_use_journal(request.user)


class JournalPagination(PageNumberPagination):
    page_size = PAGE_SIZE


class JournalViewSet(mixins.DestroyModelMixin, viewsets.ReadOnlyModelViewSet):
    """CRUD catatan perbaikan milik user yang login, plus ringkasan dampak.

    Validasi tulis memakai RepairLogForm supaya aturannya sama persis dengan web.
    """

    # session duluan biar visitor tetap dapat 403 seperti sebelumnya, token buat aplikasi mobile
    authentication_classes = [SessionAuthentication, TokenAuthentication]

    serializer_class = RepairLogSerializer
    pagination_class = JournalPagination
    permission_classes = [IsJournalMember]
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        # guide__device dipakai `log_device` saat catatan tidak punya device sendiri
        logs = logs_for(self.request.user).select_related("guide__device")
        status = self.request.query_params.get("status", "").strip()
        if status in Status.values:
            logs = logs.filter(status=status)
        return logs

    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def summary(self, request):
        """Counter dampak situs untuk semua orang, dampak pribadi hanya untuk member."""
        site = serialize_summary(site_impact_totals())
        if not can_use_journal(request.user):
            return Response({"summary": None, "site": site, "by_status": None})
        counts = status_counts(request.user)
        return Response(
            {
                "summary": serialize_summary(user_impact_summary(request.user)),
                "site": site,
                "by_status": {value: counts[value] for value in Status.values},
            }
        )

    def _lookup_pk(self, queryset, slug):
        if not slug:
            return ""
        obj = queryset.filter(slug=slug).first()
        # pk yang pasti tidak ada, biar form yang menulis pesan "tidak ditemukan"
        return obj.pk if obj else "0"

    def _form_data(self, request, log=None):
        payload = request.data
        data = {}
        for field in ("title", "status", "repaired_at", "cost_spent", "notes"):
            if field in payload:
                value = payload[field]
            else:
                value = getattr(log, field, None) if log else None
            data[field] = "" if value is None else value
        guide = payload.get("guide", log.guide.slug if log and log.guide else None)
        device = payload.get("device", log.device.slug if log and log.device else None)
        data["guide"] = self._lookup_pk(visible_guides(request.user), guide)
        data["device"] = self._lookup_pk(get_device_qs(), device)
        return data

    def _save(self, form, created=False):
        if not form.is_valid():
            errors = {
                ("non_field_errors" if key == "__all__" else key): list(messages)
                for key, messages in form.errors.items()
            }
            return Response(errors, status=400)
        log = form.save(commit=False)
        log.user = self.request.user
        log.save()
        log = logs_for(self.request.user).select_related("guide__device").get(pk=log.pk)
        return Response(self.get_serializer(log).data, status=201 if created else 200)

    def create(self, request, *args, **kwargs):
        form = RepairLogForm(self._form_data(request), user=request.user)
        return self._save(form, created=True)

    def update(self, request, *args, **kwargs):
        log = self.get_object()
        form = RepairLogForm(self._form_data(request, log), instance=log, user=request.user)
        return self._save(form)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        """Ubah status cepat, sama dengan tombol status di kartu web."""
        log = self.get_object()
        value = request.data.get("status", "")
        if value not in Status.values:
            return Response({"status": ["Status tidak valid."]}, status=400)
        log.status = value
        if value in (Status.SUCCEEDED, Status.FAILED) and not log.repaired_at:
            log.repaired_at = date.today()
        log.save()
        log = logs_for(request.user).select_related("guide__device").get(pk=log.pk)
        counts = status_counts(request.user)
        return Response(
            {
                "log": self.get_serializer(log).data,
                "summary": serialize_summary(user_impact_summary(request.user)),
                "by_status": {key: counts[key] for key in Status.values},
            }
        )

    @action(detail=False, methods=["get"], url_path="options")
    def form_options(self, request):
        """Pilihan perangkat dan panduan untuk form, plus isian awal dari ?guide=<slug>."""
        guides = visible_guides(request.user).select_related("device")
        devices = [{"slug": d.slug, "name": d.name} for d in get_device_qs()]
        guide_items = [
            {
                "slug": g.slug,
                "title": g.title,
                "device": g.device.slug if g.device else None,
                "device_name": g.device.name if g.device else None,
            }
            for g in guides
        ]
        prefill = None
        slug = request.query_params.get("guide", "")
        guide = guides.filter(slug=slug).first() if slug else None
        if guide:
            prefill = {
                "guide": guide.slug,
                "guide_title": guide.title,
                "device": guide.device.slug if guide.device else None,
                "device_name": guide.device.name if guide.device else None,
                "title": f"Perbaikan: {guide.title}"[:120],
                "status": Status.IN_PROGRESS,
            }
        return Response({"devices": devices, "guides": guide_items, "prefill": prefill})
