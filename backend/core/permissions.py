"""Deny-by-default role permissions for API views and future object policies."""

from collections.abc import Iterable

from rest_framework.permissions import BasePermission

from core.models import User


class HasAnyRole(BasePermission):
    """Allow only active authenticated users with a recognized, explicitly allowed role."""

    allowed_roles: Iterable[str] = ()

    def has_permission(self, request, view):
        user = request.user
        allowed_roles = getattr(view, "allowed_roles", self.allowed_roles)
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in User.Role.values
            and user.role in allowed_roles
        )

    def has_object_permission(self, request, view, obj):
        # Row-level policies must be explicitly supplied by a feature view.
        checker = getattr(view, "can_access_object", None)
        return bool(checker and checker(request.user, obj))


class PermissionScopedQuerysetMixin:
    """Require list/detail views to define an explicit user-scoped queryset policy."""

    def get_queryset(self):
        queryset = super().get_queryset()  # type: ignore[misc]
        scope_queryset = getattr(self, "scope_queryset", None)
        if scope_queryset is None:
            return queryset.none()
        return scope_queryset(self.request.user, queryset)  # type: ignore[attr-defined]
