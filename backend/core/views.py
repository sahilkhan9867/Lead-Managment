from django.http import HttpRequest, JsonResponse
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from core.lead_queries import apply_lead_filters
from core.models import Company, Lead, User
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

