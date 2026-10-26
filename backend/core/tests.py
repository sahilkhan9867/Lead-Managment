from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import path
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.settings import api_settings

from core.models import User
from core.permissions import HasAnyRole, PermissionScopedQuerysetMixin


class HealthEndpointTests(SimpleTestCase):
    def test_health_endpoint_returns_only_static_status(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_endpoint_does_not_allow_other_methods(self):
        response = self.client.post("/api/health/")

        self.assertEqual(response.status_code, 405)


class TestDatabaseIsolationTests(TestCase):
    def test_database_is_separate_from_the_application_database(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            current_database = cursor.fetchone()[0]

        self.assertEqual(current_database, settings.POSTGRES_TEST_DATABASE_NAME)
        self.assertNotEqual(current_database, settings.POSTGRES_DATABASE_NAME)


class PermissionProbeView(PermissionScopedQuerysetMixin, GenericAPIView):
    queryset = User.objects.all()
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.CALLER]

    def scope_queryset(self, user, queryset):
        return queryset.filter(pk=user.pk)

    def can_access_object(self, user, obj):
        return user.pk == obj.pk

    def get(self, request, user_id):
        user = self.get_queryset().filter(pk=user_id).first()
        if user is None:
            from django.http import Http404

            raise Http404
        self.check_object_permissions(request, user)
        return Response({"id": str(user.pk)})


urlpatterns = [path("permission-probe/<int:user_id>/", PermissionProbeView.as_view())]


class AuthenticationAndPermissionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="caller",
            password="safe-test-password",
            role=User.Role.CALLER,
        )
        self.other_user = User.objects.create_user(
            username="other-caller",
            password="safe-test-password",
            role=User.Role.CALLER,
        )

    def test_login_requires_csrf_and_returns_role_mapped_identity(self):
        client = self.client_class(enforce_csrf_checks=True)
        response = client.post(
            "/api/auth/login/",
            {"username": "caller", "password": "safe-test-password"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"]["code"], "csrf_failed")

        csrf_response = client.get("/api/auth/csrf/")
        csrf_token = csrf_response.json()["csrfToken"]
        response = client.post(
            "/api/auth/login/",
            {"username": "caller", "password": "safe-test-password"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["user"]["role"], User.Role.CALLER)
        self.assertTrue(response.cookies[settings.SESSION_COOKIE_NAME]["httponly"])

        session = client.get("/api/auth/session/")
        self.assertEqual(session.status_code, status.HTTP_200_OK)
        self.assertEqual(session.json()["user"]["username"], "caller")

    def test_logout_ends_the_authenticated_session(self):
        self.client.force_login(self.user)

        response = self.client.delete("/api/auth/session/")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertNotEqual(
            self.client.get("/api/auth/session/").status_code,
            status.HTTP_200_OK,
        )

    def test_unknown_role_cannot_sign_in(self):
        unassigned = User.objects.create_user(
            username="unassigned", password="safe-test-password", role="unknown"
        )

        response = self.client.post(
            "/api/auth/login/",
            {"username": unassigned.username, "password": "safe-test-password"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_user_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            "/api/auth/login/",
            {"username": "caller", "password": "safe-test-password"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_api_errors_use_shared_envelope_and_pagination_defaults_are_documented(self):
        response = self.client.get("/api/auth/session/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            set(response.json()),
            {"error"},
        )
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "fields"},
        )
        self.assertIs(api_settings.DEFAULT_PAGINATION_CLASS, PageNumberPagination)
        self.assertEqual(api_settings.PAGE_SIZE, 25)

    @override_settings(ROOT_URLCONF=__name__)
    def test_role_gate_denies_anonymous_and_disallowed_role(self):
        self.assertEqual(
            self.client.get(f"/permission-probe/{self.user.pk}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        manager = User.objects.create_user(
            username="manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.client.force_login(manager)

        response = self.client.get(f"/permission-probe/{self.user.pk}/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(ROOT_URLCONF=__name__)
    def test_direct_identifier_cannot_read_another_users_record(self):
        self.client.force_login(self.user)

        own_response = self.client.get(f"/permission-probe/{self.user.pk}/")
        other_response = self.client.get(f"/permission-probe/{self.other_user.pk}/")

        self.assertEqual(own_response.status_code, status.HTTP_200_OK)
        self.assertEqual(other_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_object_permission_denies_views_without_an_explicit_checker(self):
        permission = HasAnyRole()

        self.assertFalse(permission.has_object_permission(None, object(), self.user))

