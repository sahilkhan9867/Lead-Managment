from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from rest_framework import generics, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.duplicate_reviews import accessible_candidate_pairs
from core.import_service import (
    ImportFileError,
    _company_for,
    _mapped_data,
    inspect_rows,
    parse_upload,
    validate_mapping,
)
from core.lead_queries import apply_lead_filters
from core.models import Company, DuplicateResolution, ImportBatch, ImportRow, Lead, User
from core.permissions import HasAnyRole, PermissionScopedQuerysetMixin
from core.serializers import CompanySerializer, LeadSerializer

LEAD_EDIT_ROLES = [User.Role.ADMIN, User.Role.MANAGER, User.Role.CALLER]


@api_view(["GET"])
@permission_classes([AllowAny])
def health(_request):
    """Liveness endpoint; intentionally returns no configuration or secret data."""
    return Response({"status": "ok"})


class CompanyChoicesView(PermissionScopedQuerysetMixin, generics.ListAPIView):
    """Expose only the company labels needed by the lead form."""

    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES
    pagination_class = None
    queryset = Company.objects.only("id", "name")[:200]

    def scope_queryset(self, user, queryset):
        return queryset if user.role in LEAD_EDIT_ROLES else queryset.none()

    def list(self, request, *args, **kwargs):
        return Response(
            [{"id": company.pk, "name": company.name} for company in self.get_queryset()]
        )


class LeadListCreateView(PermissionScopedQuerysetMixin, generics.ListCreateAPIView):
    queryset = Lead.objects.select_related("company", "owner")
    serializer_class = LeadSerializer
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def scope_queryset(self, user, queryset):
        if user.role in (User.Role.ADMIN, User.Role.MANAGER):
            return queryset
        if user.role == User.Role.CALLER:
            return queryset.filter(owner=user)
        return queryset.none()

    def get_queryset(self):
        scoped_queryset = super().get_queryset()
        return apply_lead_filters(scoped_queryset, self.request.query_params)


class CompanyCreateView(generics.CreateAPIView):
    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES


class LeadDetailView(PermissionScopedQuerysetMixin, generics.RetrieveUpdateAPIView):
    queryset = Lead.objects.select_related("company")
    serializer_class = LeadSerializer
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def scope_queryset(self, user, queryset):
        if user.role in (User.Role.ADMIN, User.Role.MANAGER):
            return queryset
        if user.role == User.Role.CALLER:
            return queryset.filter(owner=user)
        return queryset.none()

    def can_access_object(self, user, obj):
        if not user.is_active:
            return False
        if user.role in (User.Role.ADMIN, User.Role.MANAGER):
            return True
        return user.role == User.Role.CALLER and obj.owner_id == user.pk


class DuplicateCandidateSerializer(serializers.Serializer):
    lead_low = LeadSerializer(read_only=True)
    lead_high = LeadSerializer(read_only=True)
    reasons = serializers.ListField(child=serializers.CharField())


class DuplicateDecisionSerializer(serializers.Serializer):
    lead_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=2, max_length=2
    )
    decision = serializers.ChoiceField(choices=DuplicateResolution.Decision.choices)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class DuplicateReviewView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN, User.Role.MANAGER]

    def get(self, request):
        return Response(
            DuplicateCandidateSerializer(accessible_candidate_pairs(request.user), many=True).data
        )

    def post(self, request):
        serializer = DuplicateDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        low_id, high_id = sorted(serializer.validated_data["lead_ids"])
        if low_id == high_id:
            raise serializers.ValidationError({"lead_ids": "Choose two different leads."})
        with transaction.atomic():
            leads = list(Lead.objects.select_for_update().filter(pk__in=[low_id, high_id]))
            if len(leads) != 2:
                raise serializers.ValidationError({"lead_ids": "Both leads must exist."})
            resolution, _created = DuplicateResolution.objects.update_or_create(
                lead_low_id=low_id,
                lead_high_id=high_id,
                defaults={
                    "decision": serializer.validated_data["decision"],
                    "reason": serializer.validated_data.get("reason", "").strip(),
                    "resolved_by": request.user,
                },
            )
        return Response(
            {"id": resolution.pk, "decision": resolution.decision}, status=status.HTTP_200_OK
        )


class ImportBatchSerializer(serializers.ModelSerializer):
    uploaded_by = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "filename",
            "uploaded_by",
            "created_at",
            "accepted_count",
            "rejected_count",
            "duplicate_count",
        ]


class ImportRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportRow
        fields = ["row_number", "status", "reason", "lead"]


class ImportPermissionView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN]
    parser_classes = [MultiPartParser, FormParser]

    def parse(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Choose a CSV or XLSX file."})
        try:
            headers, rows = parse_upload(upload)
            mapping_raw = request.data.get("mapping")
            mapping = validate_mapping(mapping_raw, headers) if mapping_raw else None
            return upload, headers, rows, mapping
        except ImportFileError as exc:
            raise serializers.ValidationError({"file": str(exc)}) from exc


class ImportPreviewView(ImportPermissionView):
    def post(self, request):
        _upload, headers, rows, mapping = self.parse(request)
        if mapping is None:
            sample = [[value for value in row] for _number, row in rows[:5]]
            return Response({"headers": headers, "sample_rows": sample, "row_count": len(rows)})
        outcomes = inspect_rows(headers, rows, mapping)
        return Response(
            {
                "headers": headers,
                "counts": {
                    name: sum(row["status"] == name for row in outcomes)
                    for name in ("accepted", "rejected", "duplicate")
                },
                "rows": outcomes[:100],
                "rows_truncated": len(outcomes) > 100,
            }
        )


class ImportCommitView(ImportPermissionView):
    def post(self, request):
        upload, headers, rows, mapping = self.parse(request)
        if mapping is None:
            raise serializers.ValidationError(
                {"mapping": "Provide the column mapping before importing."}
            )
        try:
            key_serializer = serializers.UUIDField()
            idempotency_key = key_serializer.run_validation(request.data.get("idempotency_key"))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError(
                {"idempotency_key": "A valid idempotency key is required."}
            ) from exc
        existing = ImportBatch.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return Response(self.batch_payload(existing), status=status.HTTP_200_OK)

        outcomes = inspect_rows(headers, rows, mapping)
        filename = (upload.name or "upload")[:255]
        with transaction.atomic():
            batch = ImportBatch.objects.create(
                idempotency_key=idempotency_key,
                filename=filename,
                uploaded_by=request.user,
            )
            for (row_number, values), outcome in zip(rows, outcomes, strict=True):
                status_value = outcome["status"]
                lead = None
                reason = str(outcome["reason"])
                if status_value == ImportRow.Status.ACCEPTED:
                    data = _mapped_data(values, headers, mapping)
                    try:
                        with transaction.atomic():
                            company = _company_for(data, create=True)
                            lead_data = {
                                key: value
                                for key, value in data.items()
                                if key
                                in {
                                    "contact_name",
                                    "designation",
                                    "business_email",
                                    "phone",
                                    "city",
                                    "country",
                                    "industry",
                                    "source",
                                    "logistics_needs",
                                    "trade_lanes",
                                }
                            }
                            if not lead_data.get("source"):
                                lead_data["source"] = "CSV/XLSX import"
                            if company:
                                lead_data["company"] = company.pk
                            lead_serializer = LeadSerializer(data=lead_data)
                            lead_serializer.is_valid(raise_exception=True)
                            lead = lead_serializer.save()
                    except serializers.ValidationError as exc:
                        status_value = ImportRow.Status.REJECTED
                        reason = (
                            "; ".join(
                                str(message)
                                for messages in exc.detail.values()
                                for message in (
                                    messages if isinstance(messages, list) else [messages]
                                )
                            )
                            if isinstance(exc.detail, dict)
                            else str(exc.detail)
                        )
                    except IntegrityError:
                        status_value = ImportRow.Status.REJECTED
                        reason = "Could not save this row because it conflicts with existing data."
                ImportRow.objects.create(
                    batch=batch,
                    row_number=row_number,
                    status=status_value,
                    reason=reason[:500],
                    lead=lead,
                )
            batch.accepted_count = batch.rows.filter(status=ImportRow.Status.ACCEPTED).count()
            batch.rejected_count = batch.rows.filter(status=ImportRow.Status.REJECTED).count()
            batch.duplicate_count = batch.rows.filter(status=ImportRow.Status.DUPLICATE).count()
            batch.save(update_fields=["accepted_count", "rejected_count", "duplicate_count"])
        return Response(self.batch_payload(batch), status=status.HTTP_201_CREATED)

    @staticmethod
    def batch_payload(batch):
        return {
            **ImportBatchSerializer(batch).data,
            "rows": ImportRowSerializer(batch.rows.all(), many=True).data,
        }


class ImportBatchListView(generics.ListAPIView):
    serializer_class = ImportBatchSerializer
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN]
    queryset = ImportBatch.objects.select_related("uploaded_by").all()


class ImportBatchDetailView(generics.RetrieveAPIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN]
    queryset = ImportBatch.objects.select_related("uploaded_by").prefetch_related("rows")

    def retrieve(self, request, *args, **kwargs):
        batch = self.get_object()
        return Response(ImportCommitView.batch_payload(batch))


def csrf_failure_view(_request: HttpRequest, reason: str = "") -> JsonResponse:
    del reason
    return JsonResponse(
        {
            "error": {
                "code": "csrf_failed",
                "message": "Your security token expired. Refresh and try again.",
                "fields": {},
            }
        },
        status=403,
    )
