from django.http import HttpRequest, JsonResponse
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework import serializers, status
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from core.lead_queries import apply_lead_filters
from core.duplicate_reviews import accessible_candidate_pairs
from core.models import Company, DuplicateResolution, Lead, User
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
        return Response(DuplicateCandidateSerializer(accessible_candidate_pairs(request.user), many=True).data)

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
        return Response({"id": resolution.pk, "decision": resolution.decision}, status=status.HTTP_200_OK)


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

