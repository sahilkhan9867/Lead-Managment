from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.http import QueryDict
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import path
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import GenericAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.settings import api_settings

from core.lead_queries import apply_lead_filters
from core.models import (
    CallActivity,
    CallActivityEvent,
    CallNoteCorrection,
    Company,
    FollowUp,
    FollowUpEvent,
    Lead,
    LeadProfileReference,
    LeadProfileReferenceEvent,
    Notification,
    QualificationDecision,
    User,
)
from core.normalization import (
    normalize_domain,
    normalize_email,
    normalize_name,
    normalize_phone,
)
from core.permissions import HasAnyRole, PermissionScopedQuerysetMixin
from core.serializers import CompanySerializer, LeadSerializer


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


class LeadNormalizationTests(SimpleTestCase):
    def test_name_email_phone_and_domain_normalization(self):
        self.assertEqual(normalize_name("  ACME   Logistics "), "acme logistics")
        self.assertEqual(normalize_email("  Sales@Example.COM "), "sales@example.com")
        self.assertEqual(normalize_phone(" +91 (987) 654-3210 "), "+919876543210")
        self.assertEqual(
            normalize_domain("HTTPS://WWW.Example.COM./about"),
            "www.example.com",
        )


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


class CompanyAndLeadModelTests(TestCase):
    def test_company_normalizes_identity_and_allows_shared_domains(self):
        first = Company.objects.create(
            name="  Example   Logistics ",
            domain="HTTPS://EXAMPLE.COM./about",
        )
        second = Company.objects.create(name="Example Subsidiary", domain="example.com")

        first.refresh_from_db()
        self.assertEqual(first.name, "Example Logistics")
        self.assertEqual(first.normalized_name, "example logistics")
        self.assertEqual(first.domain, "example.com")
        self.assertEqual(second.domain, first.domain)
        self.assertEqual(Company.objects.filter(domain="example.com").count(), 2)

    def test_lead_normalizes_search_fields_and_keeps_optional_facts_nullable(self):
        lead = Lead.objects.create(
            contact_name="  Priya   Rao ",
            business_email="  Priya.Rao@Example.COM ",
            phone=" +91 (987) 654-3210 ",
            designation=" Logistics Director ",
            source=" Website form ",
        )

        lead.refresh_from_db()
        self.assertEqual(lead.contact_name, "Priya Rao")
        self.assertEqual(lead.normalized_contact_name, "priya rao")
        self.assertEqual(lead.business_email, "priya.rao@example.com")
        self.assertEqual(lead.normalized_email, "priya.rao@example.com")
        self.assertEqual(lead.phone, "+919876543210")
        self.assertEqual(lead.normalized_phone, "+919876543210")
        self.assertEqual(lead.designation, "Logistics Director")
        self.assertIsNone(lead.company)
        self.assertIsNone(lead.owner)
        self.assertEqual(lead.stage, Lead.Stage.DISCOVERED)

    def test_company_alone_satisfies_minimum_lead_intake(self):
        company = Company.objects.create(name="Example Logistics")

        lead = Lead.objects.create(contact_name="Morgan Lee", company=company)

        self.assertEqual(lead.company, company)
        self.assertEqual(lead.business_email, "")
        self.assertEqual(lead.phone, "")

    def test_email_or_phone_alone_satisfies_minimum_lead_intake(self):
        email_lead = Lead.objects.create(
            contact_name="Email Contact",
            business_email="email@example.com",
        )
        phone_lead = Lead.objects.create(
            contact_name="Phone Contact",
            phone="+1 212 555 0100",
        )

        self.assertEqual(email_lead.business_email, "email@example.com")
        self.assertEqual(phone_lead.normalized_phone, "+12125550100")

    def test_database_rejects_lead_without_any_approved_context(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Lead.objects.create(contact_name="No context")

    def test_company_delete_is_protected_when_a_context_only_lead_uses_it(self):
        company = Company.objects.create(name="Example Logistics")
        Lead.objects.create(contact_name="Morgan Lee", company=company)

        with self.assertRaises(ProtectedError):
            company.delete()

    def test_serializers_expose_derived_fields_read_only_and_validate_intake(self):
        company = Company.objects.create(name="Example Logistics")
        company_serializer = CompanySerializer(data={"name": "  Example   Company "})
        self.assertTrue(company_serializer.is_valid(), company_serializer.errors)
        self.assertEqual(company_serializer.validated_data["name"], "Example Company")

        missing_context = LeadSerializer(data={"contact_name": "Morgan Lee"})
        self.assertFalse(missing_context.is_valid())

        valid_lead = LeadSerializer(
            data={
                "contact_name": "Morgan Lee",
                "company": company.pk,
                "owner": self.make_owner().pk,
                "stage": Lead.Stage.QUALIFIED,
            }
        )
        self.assertTrue(valid_lead.is_valid(), valid_lead.errors)
        self.assertNotIn("owner", valid_lead.validated_data)
        self.assertNotIn("stage", valid_lead.validated_data)

    @staticmethod
    def make_owner():
        return User.objects.create_user(
            username="lead-owner",
            password="safe-test-password",
            role=User.Role.CALLER,
        )


class ManualLeadApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="lead-editor", password="safe-test-password", role=User.Role.CALLER
        )
        self.client.force_login(self.caller)

    def test_create_normalizes_lead_and_sets_manual_source(self):
        response = self.client.post(
            "/api/leads/",
            {
                "contact_name": "  Maya   Chen ",
                "business_email": " Maya.Chen@Example.COM ",
                "phone": "+1 (212) 555-0100",
                "owner": self.caller.pk,
                "stage": Lead.Stage.QUALIFIED,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        self.assertEqual(response.json()["contact_name"], "Maya Chen")
        self.assertEqual(response.json()["normalized_email"], "maya.chen@example.com")
        self.assertEqual(response.json()["normalized_phone"], "+12125550100")
        self.assertIsNone(response.json()["owner"])
        self.assertEqual(response.json()["stage"], Lead.Stage.DISCOVERED)
        lead = Lead.objects.get(pk=response.json()["id"])
        self.assertEqual(lead.source, "Manual entry")

    def test_create_company_supports_company_only_leads_and_validates_website(self):
        response = self.client.post(
            "/api/companies/",
            {"name": "  Example   Logistics ", "website": "https://example.com"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        self.assertEqual(response.json()["name"], "Example Logistics")
        company_id = response.json()["id"]
        lead_response = self.client.post(
            "/api/leads/",
            {"contact_name": "Morgan Lee", "company": company_id},
            content_type="application/json",
        )
        self.assertEqual(lead_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(lead_response.json()["company"], company_id)

        invalid_website = self.client.post(
            "/api/companies/",
            {"name": "Invalid Website Co", "website": "not a url"},
            content_type="application/json",
        )
        self.assertEqual(invalid_website.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("website", invalid_website.json()["error"]["fields"])

    def test_create_returns_field_errors_for_bad_email_and_phone(self):
        email_response = self.client.post(
            "/api/leads/",
            {
                "contact_name": "Maya Chen",
                "business_email": "invalid-email",
            },
            content_type="application/json",
        )
        phone_response = self.client.post(
            "/api/leads/",
            {
                "contact_name": "Maya Chen",
                "business_email": "maya@example.com",
                "phone": "call me maybe",
            },
            content_type="application/json",
        )

        self.assertEqual(email_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business_email", email_response.json()["error"]["fields"])
        self.assertEqual(phone_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone", phone_response.json()["error"]["fields"])
        self.assertEqual(Lead.objects.count(), 0)

    def test_create_requires_contact_and_business_context(self):
        response = self.client.post(
            "/api/leads/",
            {"contact_name": "Maya Chen"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Lead.objects.count(), 0)

    def test_edit_updates_allowed_fields_but_never_owner_or_stage(self):
        lead = Lead.objects.create(
            contact_name="Maya Chen", business_email="maya@example.com", owner=self.caller
        )

        response = self.client.patch(
            f"/api/leads/{lead.pk}/",
            {
                "contact_name": "  Maya   Chen ",
                "owner": self.caller.pk,
                "stage": Lead.Stage.QUALIFIED,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        lead.refresh_from_db()
        self.assertEqual(lead.contact_name, "Maya Chen")
        self.assertEqual(lead.owner, self.caller)
        self.assertEqual(lead.stage, Lead.Stage.DISCOVERED)

    def test_unauthorized_and_anonymous_users_cannot_write_leads(self):
        existing_lead = Lead.objects.create(contact_name="Existing Contact", phone="12345")
        self.client.logout()
        anonymous_response = self.client.post(
            "/api/leads/",
            {"contact_name": "Maya Chen", "phone": "12345"},
            content_type="application/json",
        )
        researcher = User.objects.create_user(
            username="research-only", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.client.force_login(researcher)
        role_response = self.client.post(
            "/api/leads/",
            {"contact_name": "Maya Chen", "phone": "12345"},
            content_type="application/json",
        )
        edit_response = self.client.patch(
            f"/api/leads/{existing_lead.pk}/",
            {"contact_name": "Unauthorized Edit"},
            content_type="application/json",
        )

        self.assertEqual(anonymous_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(role_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(edit_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Lead.objects.count(), 1)
        existing_lead.refresh_from_db()
        self.assertEqual(existing_lead.contact_name, "Existing Contact")

    def test_detail_edit_is_role_checked_and_company_choices_are_limited(self):
        company = Company.objects.create(name="Example Logistics")
        lead = Lead.objects.create(contact_name="Maya Chen", company=company, owner=self.caller)

        detail = self.client.get(f"/api/leads/{lead.pk}/")
        choices = self.client.get("/api/companies/choices/")

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(choices.json(), [{"id": company.pk, "name": company.name}])
        self.assertEqual(set(choices.json()[0]), {"id", "name"})


class LeadQueryFilterTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="filter-owner", password="safe-test-password", role=User.Role.CALLER
        )
        self.company = Company.objects.create(name="Globex Freight", domain="globex.example")
        self.maya = Lead.objects.create(
            contact_name="Maya Chen",
            business_email="maya@example.com",
            industry="International Logistics",
            source="Trade event",
            city="Singapore",
            country="Singapore",
            owner=self.owner,
        )
        self.marcus = Lead.objects.create(
            contact_name="Marcus Lane",
            company=self.company,
            industry="Freight",
            source="Referral",
            city="Dubai",
            country="UAE",
        )

    def test_search_matches_contact_email_company_name_and_domain(self):
        maya_results = apply_lead_filters(Lead.objects.all(), QueryDict("search=maya")).values_list(
            "id", flat=True
        )
        company_results = apply_lead_filters(
            Lead.objects.all(), QueryDict("search=globex.example")
        ).values_list("id", flat=True)
        self.assertEqual(list(maya_results), [self.maya.pk])
        self.assertEqual(list(company_results), [self.marcus.pk])

    def test_filter_combinations_and_unassigned_owner(self):
        params = QueryDict(f"owner={self.owner.pk}&industry=logistics&city=singapore&source=trade")
        result = apply_lead_filters(Lead.objects.all(), params)
        self.assertEqual(list(result), [self.maya])

        unassigned = apply_lead_filters(
            Lead.objects.all(), QueryDict(f"owner=unassigned&company={self.company.pk}")
        )
        self.assertEqual(list(unassigned), [self.marcus])

    def test_invalid_filter_values_return_field_errors(self):
        for key, value in [("stage", "unknown"), ("owner", "not-a-user"), ("company", "x")]:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                apply_lead_filters(Lead.objects.all(), QueryDict(f"{key}={value}"))
        with self.assertRaises(ValidationError):
            apply_lead_filters(Lead.objects.all(), QueryDict(f"search={'x' * 101}"))

    def test_created_date_range_filters_and_validates_dates(self):
        today = timezone.localdate().isoformat()
        self.assertEqual(
            list(
                apply_lead_filters(
                    Lead.objects.all(),
                    QueryDict(f"created_after={today}&created_before={today}"),
                )
            ),
            [self.marcus, self.maya],
        )
        with self.assertRaises(ValidationError):
            apply_lead_filters(Lead.objects.all(), QueryDict("created_after=2026-02-30"))
        with self.assertRaises(ValidationError):
            apply_lead_filters(
                Lead.objects.all(),
                QueryDict("created_after=2026-10-27&created_before=2026-10-26"),
            )


class LeadListApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="scoped-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.other_caller = User.objects.create_user(
            username="other-scoped-caller",
            password="safe-test-password",
            role=User.Role.CALLER,
        )
        self.company = Company.objects.create(name="Acme Shipping", domain="acme.example")
        self.owned = Lead.objects.create(
            contact_name="Maya Chen",
            business_email="maya@acme.example",
            company=self.company,
            industry="Logistics",
            city="Singapore",
            owner=self.caller,
        )
        self.other_owned = Lead.objects.create(
            contact_name="Noah Patel",
            phone="5551000",
            owner=self.other_caller,
        )
        self.unassigned = Lead.objects.create(contact_name="Unassigned Contact", phone="5552000")

    def test_caller_lists_and_opens_only_assigned_leads(self):
        self.client.force_login(self.caller)

        listing = self.client.get("/api/leads/")
        own_detail = self.client.get(f"/api/leads/{self.owned.pk}/")
        other_detail = self.client.get(f"/api/leads/{self.other_owned.pk}/")
        unassigned_detail = self.client.get(f"/api/leads/{self.unassigned.pk}/")

        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.json()["count"], 1)
        self.assertEqual(listing.json()["results"][0]["id"], self.owned.pk)
        self.assertEqual(own_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(other_detail.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(unassigned_detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_manager_and_admin_can_see_assigned_and_unassigned_leads(self):
        for role in (User.Role.MANAGER, User.Role.ADMIN):
            user = User.objects.create_user(
                username=f"{role}-reader", password="safe-test-password", role=role
            )
            self.client.force_login(user)
            response = self.client.get("/api/leads/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.json()["count"], 3)

    def test_filters_apply_inside_the_caller_scope(self):
        self.client.force_login(self.caller)
        response = self.client.get(
            f"/api/leads/?search=acme&company={self.company.pk}&industry=logistics&city=singapore"
        )
        other_owner_filter = self.client.get(f"/api/leads/?owner={self.other_caller.pk}")
        invalid_stage = self.client.get("/api/leads/?stage=unknown")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["id"], self.owned.pk)
        self.assertEqual(other_owner_filter.json()["count"], 0)
        self.assertEqual(invalid_stage.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_is_paginated_and_rejects_researcher_role(self):
        manager = User.objects.create_user(
            username="list-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        for index in range(25):
            Lead.objects.create(contact_name=f"Extra Lead {index}", phone=f"+155510{index:04d}")
        self.client.force_login(manager)
        first_page = self.client.get("/api/leads/")
        second_page = self.client.get("/api/leads/?page=2")

        researcher = User.objects.create_user(
            username="list-researcher",
            password="safe-test-password",
            role=User.Role.RESEARCHER,
        )
        self.client.force_login(researcher)
        denied = self.client.get("/api/leads/")

        self.assertEqual(first_page.json()["count"], 28)
        self.assertEqual(len(first_page.json()["results"]), 25)
        self.assertIsNotNone(first_page.json()["next"])
        self.assertEqual(len(second_page.json()["results"]), 3)
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_search_query_executes_against_five_thousand_leads(self):
        Lead.objects.bulk_create(
            [
                Lead(
                    contact_name=f"Load Probe {index:05d}",
                    normalized_contact_name=f"load probe {index:05d}",
                    phone=f"+1555{index:07d}",
                    normalized_phone=f"+1555{index:07d}",
                )
                for index in range(5_000)
            ],
            batch_size=500,
        )
        query = apply_lead_filters(Lead.objects.all(), QueryDict("search=Load Probe 04999"))

        plan = query.explain(analyze=True, buffers=True)

        self.assertEqual(query.count(), 1)
        self.assertIn("Execution Time", plan)


class CallActivityApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="activity-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.other_caller = User.objects.create_user(
            username="activity-other", password="safe-test-password", role=User.Role.CALLER
        )
        self.manager = User.objects.create_user(
            username="activity-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.admin = User.objects.create_user(
            username="activity-admin", password="safe-test-password", role=User.Role.ADMIN
        )
        self.researcher = User.objects.create_user(
            username="activity-researcher", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.owned_lead = Lead.objects.create(
            contact_name="Assigned Prospect", phone="5550101", owner=self.caller
        )
        self.other_lead = Lead.objects.create(
            contact_name="Other Prospect", phone="5550102", owner=self.other_caller
        )
        self.unassigned_lead = Lead.objects.create(
            contact_name="Unassigned Prospect", phone="5550103"
        )
        self.call_at = timezone.now().isoformat()

    def create_call(
        self,
        lead,
        *,
        status_value="completed",
        disposition="interested",
        note="Discussed freight needs.",
    ):
        return self.client.post(
            f"/api/leads/{lead.pk}/calls/",
            {
                "call_at": self.call_at,
                "status": status_value,
                "disposition": disposition,
                "note": note,
            },
            content_type="application/json",
        )

    def test_assigned_caller_can_record_a_call_with_attribution_and_no_stage_change(self):
        self.client.force_login(self.caller)

        response = self.create_call(self.owned_lead)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        activity = CallActivity.objects.get()
        self.assertEqual(activity.created_by, self.caller)
        self.assertEqual(activity.disposition, CallActivity.Disposition.INTERESTED)
        self.assertTrue(activity.created_at)
        self.assertEqual(self.owned_lead.stage, Lead.Stage.DISCOVERED)
        event = CallActivityEvent.objects.get(activity=activity)
        self.assertEqual(event.actor, self.caller)
        self.assertEqual(event.disposition, CallActivity.Disposition.INTERESTED)

    def test_callers_cannot_view_or_write_unassigned_or_other_owned_lead_notes(self):
        CallActivity.objects.create(
            lead=self.other_lead,
            call_at=timezone.now(),
            status=CallActivity.Status.COMPLETED,
            disposition=CallActivity.Disposition.FOLLOW_UP,
            note="Private note",
            created_by=self.other_caller,
        )
        self.client.force_login(self.caller)

        other_read = self.client.get(f"/api/leads/{self.other_lead.pk}/calls/")
        unassigned_read = self.client.get(f"/api/leads/{self.unassigned_lead.pk}/calls/")
        other_write = self.create_call(self.other_lead)
        unassigned_write = self.create_call(self.unassigned_lead)

        self.assertEqual(other_read.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(unassigned_read.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(other_write.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(unassigned_write.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(CallActivity.objects.count(), 1)

    def test_managers_can_view_notes_for_all_leads_and_researchers_are_denied(self):
        CallActivity.objects.create(
            lead=self.other_lead,
            call_at=timezone.now(),
            status=CallActivity.Status.COMPLETED,
            disposition=CallActivity.Disposition.NOT_INTERESTED,
            note="Business-only note",
            created_by=self.other_caller,
        )
        self.client.force_login(self.manager)
        manager_response = self.client.get(f"/api/leads/{self.other_lead.pk}/calls/")
        self.client.force_login(self.admin)
        admin_response = self.client.get(f"/api/leads/{self.other_lead.pk}/calls/")
        self.client.force_login(self.researcher)
        researcher_response = self.client.get(f"/api/leads/{self.other_lead.pk}/calls/")

        self.assertEqual(manager_response.status_code, status.HTTP_200_OK)
        self.assertEqual(manager_response.json()["results"][0]["note"], "Business-only note")
        self.assertEqual(admin_response.status_code, status.HTTP_200_OK)
        self.assertEqual(admin_response.json()["results"][0]["note"], "Business-only note")
        self.assertEqual(researcher_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_only_three_dispositions_are_accepted_and_completed_calls_require_one(self):
        self.client.force_login(self.caller)

        no_disposition = self.create_call(self.owned_lead, disposition="")
        other_disposition = self.create_call(self.owned_lead, disposition="No answer")
        valid_dispositions = [
            self.create_call(self.owned_lead, disposition=value)
            for value in ("interested", "follow_up", "not_interested")
        ]

        self.assertEqual(no_disposition.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(other_disposition.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(
            all(response.status_code == status.HTTP_201_CREATED for response in valid_dispositions)
        )

    def test_scheduled_call_completion_is_audited_and_stale_update_is_rejected(self):
        self.client.force_login(self.caller)
        response = self.create_call(self.owned_lead, status_value="scheduled", disposition="")
        activity_id = response.json()["id"]

        completed = self.client.post(
            f"/api/calls/{activity_id}/state/",
            {
                "expected_status": "scheduled",
                "new_status": "completed",
                "disposition": "follow_up",
                "reason": "The call took place.",
            },
            content_type="application/json",
        )
        stale = self.client.post(
            f"/api/calls/{activity_id}/state/",
            {
                "expected_status": "scheduled",
                "new_status": "cancelled",
                "reason": "Stale attempt.",
            },
            content_type="application/json",
        )

        self.assertEqual(completed.status_code, status.HTTP_200_OK, completed.content)
        self.assertEqual(stale.status_code, 409)
        activity = CallActivity.objects.get(pk=activity_id)
        self.assertEqual(activity.status, CallActivity.Status.COMPLETED)
        event = activity.events.order_by("-created_at").first()
        self.assertEqual(event.actor, self.caller)
        self.assertEqual(event.disposition, CallActivity.Disposition.FOLLOW_UP)
        self.assertEqual(event.reason, "The call took place.")

    def test_scheduled_call_cancellation_is_audited_and_terminal(self):
        self.client.force_login(self.caller)
        response = self.create_call(self.owned_lead, status_value="scheduled", disposition="")
        activity_id = response.json()["id"]
        cancelled = self.client.post(
            f"/api/calls/{activity_id}/state/",
            {
                "expected_status": "scheduled",
                "new_status": "cancelled",
                "reason": "The prospect requested cancellation.",
            },
            content_type="application/json",
        )

        self.assertEqual(cancelled.status_code, status.HTTP_200_OK, cancelled.content)
        activity = CallActivity.objects.get(pk=activity_id)
        event = activity.events.order_by("-created_at").first()
        self.assertEqual(activity.status, CallActivity.Status.CANCELLED)
        self.assertEqual(activity.disposition, "")
        self.assertEqual(event.actor, self.caller)
        self.assertEqual(event.reason, "The prospect requested cancellation.")
        self.assertTrue(event.created_at)

    def test_manager_can_append_attributed_correction_to_any_lead(self):
        activity = CallActivity.objects.create(
            lead=self.other_lead,
            call_at=timezone.now(),
            status=CallActivity.Status.COMPLETED,
            disposition=CallActivity.Disposition.FOLLOW_UP,
            note="Original note.",
            created_by=self.other_caller,
        )
        self.client.force_login(self.manager)

        response = self.client.post(
            f"/api/calls/{activity.pk}/corrections/",
            {"text": "Corrected note text."},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        correction = CallNoteCorrection.objects.get(activity=activity)
        self.assertEqual(correction.corrected_by, self.manager)
        self.assertTrue(correction.created_at)
        activity.refresh_from_db()
        self.assertEqual(activity.note, "Original note.")

    def test_note_correction_is_append_only_attributed_and_scoped(self):
        self.client.force_login(self.caller)
        response = self.create_call(self.owned_lead, note="Original business note.")
        activity_id = response.json()["id"]

        correction_response = self.client.post(
            f"/api/calls/{activity_id}/corrections/",
            {
                "text": "Corrected detail: shipment volume was 12 containers.",
                "reason": "Transcription correction.",
            },
            content_type="application/json",
        )
        other_activity = CallActivity.objects.create(
            lead=self.other_lead,
            call_at=timezone.now(),
            status=CallActivity.Status.COMPLETED,
            disposition=CallActivity.Disposition.INTERESTED,
            note="Other note",
            created_by=self.other_caller,
        )
        other_user_correction = self.client.post(
            f"/api/calls/{other_activity.pk}/corrections/",
            {"text": "Unauthorized correction."},
            content_type="application/json",
        )
        self.client.force_login(self.researcher)
        researcher_correction = self.client.post(
            f"/api/calls/{activity_id}/corrections/",
            {"text": "Researcher must not see or edit call notes."},
            content_type="application/json",
        )

        activity = CallActivity.objects.get(pk=activity_id)
        correction = CallNoteCorrection.objects.get(activity=activity)
        self.assertEqual(correction_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(other_user_correction.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(researcher_correction.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(activity.note, "Original business note.")
        self.assertEqual(correction.text, "Corrected detail: shipment volume was 12 containers.")
        self.assertEqual(correction.corrected_by, self.caller)
        self.assertTrue(correction.created_at)
        self.assertEqual(correction.reason, "Transcription correction.")


class FollowUpApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="follow-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.next_caller = User.objects.create_user(
            username="follow-next", password="safe-test-password", role=User.Role.CALLER
        )
        self.manager = User.objects.create_user(
            username="follow-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.admin = User.objects.create_user(
            username="follow-admin", password="safe-test-password", role=User.Role.ADMIN
        )
        self.researcher = User.objects.create_user(
            username="follow-researcher", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.lead = Lead.objects.create(
            contact_name="Follow-up Prospect", phone="5551001", owner=self.caller
        )
        self.other_lead = Lead.objects.create(
            contact_name="Other Prospect", phone="5551002", owner=self.next_caller
        )
        self.unassigned = Lead.objects.create(contact_name="Open Prospect", phone="5551003")

    def create_follow_up(
        self, lead=None, *, due_at=None, assigned_to=None, reason="Call next week"
    ):
        return self.client.post(
            f"/api/leads/{(lead or self.lead).pk}/follow-ups/",
            {
                "due_at": due_at or (timezone.now() + timezone.timedelta(days=1)).isoformat(),
                "assigned_to": assigned_to or self.caller.pk,
                "reason": reason,
            },
            content_type="application/json",
        )

    def test_assigned_caller_can_schedule_reschedule_and_complete_with_history(self):
        self.client.force_login(self.caller)
        created = self.create_follow_up()
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.content)
        follow_up_id = created.json()["id"]
        first_event = FollowUpEvent.objects.get(follow_up_id=follow_up_id)
        self.assertEqual(first_event.actor, self.caller)
        self.assertEqual(first_event.kind, FollowUpEvent.Kind.CREATED)
        self.assertTrue(timezone.is_aware(FollowUp.objects.get(pk=follow_up_id).due_at))

        new_due = (timezone.now() + timezone.timedelta(days=2)).isoformat()
        rescheduled = self.client.post(
            f"/api/follow-ups/{follow_up_id}/reschedule/",
            {
                "expected_due_at": created.json()["due_at"],
                "due_at": new_due,
                "reason": "Prospect requested later.",
            },
            content_type="application/json",
        )
        self.assertEqual(rescheduled.status_code, status.HTTP_200_OK, rescheduled.content)
        completed = self.client.post(
            f"/api/follow-ups/{follow_up_id}/state/",
            {
                "expected_status": "scheduled",
                "new_status": "completed",
                "reason": "Call completed.",
            },
            content_type="application/json",
        )
        stale = self.client.post(
            f"/api/follow-ups/{follow_up_id}/state/",
            {"expected_status": "scheduled", "new_status": "cancelled", "reason": "Stale action."},
            content_type="application/json",
        )
        self.assertEqual(completed.status_code, status.HTTP_200_OK)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(FollowUp.objects.get(pk=follow_up_id).status, FollowUp.Status.COMPLETED)
        self.assertEqual(
            list(
                FollowUpEvent.objects.filter(follow_up_id=follow_up_id).values_list(
                    "kind", flat=True
                )
            ),
            ["created", "rescheduled", "completed"],
        )

    def test_offset_required_and_assignment_rules_enforced(self):
        self.client.force_login(self.caller)
        naive = self.create_follow_up(due_at="2030-01-01T10:00:00")
        wrong_owner = self.create_follow_up(assigned_to=self.next_caller.pk)
        other_lead = self.create_follow_up(lead=self.other_lead, assigned_to=self.next_caller.pk)
        self.assertEqual(naive.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(wrong_owner.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(other_lead.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(FollowUp.objects.count(), 0)

        self.client.force_login(self.manager)
        bad_unassigned_owner = self.create_follow_up(
            lead=self.unassigned, assigned_to=self.caller.pk
        )
        allowed_unassigned_owner = self.create_follow_up(
            lead=self.unassigned, assigned_to=self.admin.pk
        )
        self.assertEqual(bad_unassigned_owner.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            allowed_unassigned_owner.status_code,
            status.HTTP_201_CREATED,
            allowed_unassigned_owner.content,
        )

    def test_researchers_are_denied_and_managers_can_read_all(self):
        self.client.force_login(self.caller)
        self.assertEqual(self.create_follow_up().status_code, status.HTTP_201_CREATED)
        self.client.force_login(self.manager)
        self.assertEqual(
            self.client.get(f"/api/leads/{self.lead.pk}/follow-ups/").status_code,
            status.HTTP_200_OK,
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(f"/api/leads/{self.lead.pk}/follow-ups/").status_code,
            status.HTTP_200_OK,
        )
        self.client.force_login(self.researcher)
        self.assertEqual(
            self.client.get(f"/api/leads/{self.lead.pk}/follow-ups/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_reassignment_transfers_pending_only_and_records_prior_owner(self):
        self.client.force_login(self.caller)
        pending = self.create_follow_up().json()
        completed = self.create_follow_up(reason="Will complete").json()
        self.client.post(
            f"/api/follow-ups/{completed['id']}/state/",
            {"expected_status": "scheduled", "new_status": "completed", "reason": "Done."},
            content_type="application/json",
        )
        self.client.force_login(self.manager)
        response = self.client.post(
            f"/api/leads/{self.lead.pk}/assignment/",
            {
                "owner": self.next_caller.pk,
                "expected_owner": self.caller.pk,
                "reason": "Workload balance.",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        pending_obj = FollowUp.objects.get(pk=pending["id"])
        completed_obj = FollowUp.objects.get(pk=completed["id"])
        self.assertEqual(pending_obj.assigned_to, self.next_caller)
        self.assertEqual(
            pending_obj.events.order_by("created_at", "id").last().previous_assignee, self.caller
        )
        self.assertEqual(completed_obj.assigned_to, self.caller)
        self.assertEqual(completed_obj.status, FollowUp.Status.COMPLETED)

    def test_overdue_is_derived_and_terminal_followups_are_not_overdue(self):
        self.client.force_login(self.caller)
        past = self.create_follow_up(
            due_at=(timezone.now() - timezone.timedelta(minutes=1)).isoformat()
        )
        self.assertEqual(past.status_code, status.HTTP_201_CREATED)
        self.assertTrue(past.json()["is_overdue"])
        follow_up_id = past.json()["id"]
        cancelled = self.client.post(
            f"/api/follow-ups/{follow_up_id}/state/",
            {
                "expected_status": "scheduled",
                "new_status": "cancelled",
                "reason": "No longer needed.",
            },
            content_type="application/json",
        )
        self.assertFalse(cancelled.json()["is_overdue"])


class NotificationApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="notice-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.other_caller = User.objects.create_user(
            username="notice-other", password="safe-test-password", role=User.Role.CALLER
        )
        self.manager = User.objects.create_user(
            username="notice-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.researcher = User.objects.create_user(
            username="notice-researcher", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.lead = Lead.objects.create(contact_name="Private Contact Name", phone="5552001")

    def test_assignment_event_creates_private_idempotent_notification(self):
        self.client.force_login(self.manager)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/leads/{self.lead.pk}/assignment/",
                {"owner": self.caller.pk, "expected_owner": None, "reason": "Work assignment."},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        notification = Notification.objects.get(recipient=self.caller)
        self.assertEqual(notification.kind, Notification.Kind.ASSIGNMENT)
        self.assertNotIn("Private Contact Name", notification.summary)

        own = self.client.get("/api/notifications/")
        self.client.force_login(self.other_caller)
        other = self.client.get("/api/notifications/")
        self.assertEqual(own.status_code, status.HTTP_200_OK)
        self.assertEqual(len(own.json()["results"]), 0)
        self.assertEqual(other.json()["results"], [])

        self.client.force_login(self.caller)
        mine = self.client.get("/api/notifications/")
        self.assertEqual(mine.json()["unread_count"], 1)
        self.assertEqual(mine.json()["results"][0]["summary"], "A lead was assigned to you.")
        self.assertEqual(Notification.objects.filter(recipient=self.caller).count(), 1)

    def test_follow_up_events_and_overdue_alerts_are_deduplicated(self):
        self.client.force_login(self.manager)
        assignment = self.client.post(
            f"/api/leads/{self.lead.pk}/assignment/",
            {"owner": self.caller.pk, "expected_owner": None, "reason": "Work assignment."},
            content_type="application/json",
        )
        self.assertEqual(assignment.status_code, status.HTTP_200_OK)
        due_at = (timezone.now() - timezone.timedelta(minutes=2)).isoformat()
        created = self.client.post(
            f"/api/leads/{self.lead.pk}/follow-ups/",
            {"due_at": due_at, "assigned_to": self.caller.pk, "reason": "Call today."},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.content)
        follow_up_id = created.json()["id"]
        self.client.force_login(self.caller)
        first = self.client.get("/api/notifications/")
        second = self.client.get("/api/notifications/")
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.json()["unread_count"], first.json()["unread_count"])
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.caller, kind=Notification.Kind.OVERDUE
            ).count(),
            1,
        )
        overdue = Notification.objects.get(recipient=self.caller, kind=Notification.Kind.OVERDUE)
        self.assertEqual(overdue.follow_up_id, follow_up_id)

    def test_mark_read_is_idempotent_and_notifications_are_private(self):
        notification = Notification.objects.create(
            recipient=self.caller,
            kind=Notification.Kind.ASSIGNMENT,
            summary="A lead was assigned to you.",
            lead=self.lead,
            event_key="test:private-notification",
        )
        self.client.force_login(self.other_caller)
        denied = self.client.post(f"/api/notifications/{notification.pk}/read/")
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_login(self.caller)
        marked = self.client.post(f"/api/notifications/{notification.pk}/read/")
        marked_again = self.client.post(f"/api/notifications/{notification.pk}/read/")
        self.assertEqual(marked.status_code, status.HTTP_200_OK)
        self.assertEqual(marked.json()["read_at"], marked_again.json()["read_at"])
        self.assertEqual(self.client.get("/api/notifications/").json()["unread_count"], 0)
        self.client.force_login(self.researcher)
        self.assertEqual(
            self.client.get("/api/notifications/").status_code, status.HTTP_403_FORBIDDEN
        )


class QualificationApiTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user(
            username="qual-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.admin = User.objects.create_user(
            username="qual-admin", password="safe-test-password", role=User.Role.ADMIN
        )
        self.caller = User.objects.create_user(
            username="qual-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.other_caller = User.objects.create_user(
            username="qual-other", password="safe-test-password", role=User.Role.CALLER
        )
        self.researcher = User.objects.create_user(
            username="qual-researcher", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.lead = Lead.objects.create(
            contact_name="Qualification Prospect", phone="5553001", owner=self.caller
        )
        self.other_lead = Lead.objects.create(
            contact_name="Private Prospect", phone="5553002", owner=self.other_caller
        )

    def submit(
        self,
        *,
        decision="qualified",
        expected_id=None,
        reason="Fits approved profile",
        evidence="https://example.test/source",
    ):
        return self.client.post(
            f"/api/leads/{self.lead.pk}/qualification/",
            {
                "expected_decision_id": expected_id,
                "decision": decision,
                "reason": reason,
                "evidence_reference": evidence,
            },
            content_type="application/json",
        )

    def test_manager_can_record_decision_without_changing_stage_or_handoff(self):
        self.client.force_login(self.manager)
        response = self.submit()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        decision = QualificationDecision.objects.get()
        self.assertEqual(decision.decided_by, self.manager)
        self.assertEqual(decision.decision, QualificationDecision.Decision.QUALIFIED)
        self.assertEqual(self.lead.stage, Lead.Stage.DISCOVERED)
        current = self.client.get(f"/api/leads/{self.lead.pk}/qualification/")
        self.assertEqual(current.json()["current"]["id"], decision.pk)
        self.assertEqual(current.json()["handoff_readiness"], "not_assessed")

    def test_admin_can_reject_and_evidence_is_required(self):
        self.client.force_login(self.admin)
        missing_evidence = self.submit(evidence="")
        rejected = self.submit(
            decision="not_qualified",
            reason="Does not meet current service area needs.",
            evidence="CRM research reference 42",
        )
        self.assertEqual(missing_evidence.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(rejected.status_code, status.HTTP_201_CREATED, rejected.content)
        self.assertEqual(rejected.json()["decision"], "not_qualified")

    def test_withdrawal_is_append_only_and_stale_updates_conflict(self):
        self.client.force_login(self.manager)
        first = self.submit()
        first_id = first.json()["id"]
        stale = self.submit(decision="not_qualified", expected_id=None)
        withdrawn = self.submit(
            decision="withdrawn",
            expected_id=first_id,
            reason="Evidence was entered against the wrong lead.",
            evidence="",
        )
        second_withdraw = self.submit(
            decision="withdrawn", expected_id=withdrawn.json()["id"], evidence=""
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(withdrawn.status_code, status.HTTP_201_CREATED, withdrawn.content)
        self.assertEqual(second_withdraw.status_code, status.HTTP_400_BAD_REQUEST)
        history = self.client.get(f"/api/leads/{self.lead.pk}/qualification/").json()["history"]
        self.assertEqual([entry["decision"] for entry in history], ["withdrawn", "qualified"])

    def test_callers_can_read_only_assigned_leads_and_cannot_decide(self):
        self.client.force_login(self.caller)
        own = self.client.get(f"/api/leads/{self.lead.pk}/qualification/")
        other = self.client.get(f"/api/leads/{self.other_lead.pk}/qualification/")
        write = self.submit()
        self.assertEqual(own.status_code, status.HTTP_200_OK)
        self.assertEqual(other.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(write.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_login(self.researcher)
        self.assertEqual(
            self.client.get(f"/api/leads/{self.lead.pk}/qualification/").status_code,
            status.HTTP_403_FORBIDDEN,
        )


class ProfileReferenceApiTests(TestCase):
    def setUp(self):
        self.caller = User.objects.create_user(
            username="profile-caller", password="safe-test-password", role=User.Role.CALLER
        )
        self.other_caller = User.objects.create_user(
            username="profile-other", password="safe-test-password", role=User.Role.CALLER
        )
        self.manager = User.objects.create_user(
            username="profile-manager", password="safe-test-password", role=User.Role.MANAGER
        )
        self.researcher = User.objects.create_user(
            username="profile-researcher", password="safe-test-password", role=User.Role.RESEARCHER
        )
        self.lead = Lead.objects.create(
            contact_name="Profile Prospect", phone="5554001", owner=self.caller
        )
        self.other_lead = Lead.objects.create(
            contact_name="Other Profile Prospect", phone="5554002", owner=self.other_caller
        )

    def add_reference(
        self,
        *,
        lead=None,
        platform="linkedin",
        url="https://www.linkedin.com/in/profile-person",
        source="Provided by the prospect",
    ):
        return self.client.post(
            f"/api/leads/{(lead or self.lead).pk}/profiles/",
            {"platform": platform, "url": url, "source": source},
            content_type="application/json",
        )

    def test_adds_unverified_reference_with_actor_time_and_manual_source(self):
        self.client.force_login(self.caller)
        response = self.add_reference(
            url="https://www.linkedin.com/in/profile-person?utm_source=test#bio"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.content)
        reference = LeadProfileReference.objects.get()
        event = LeadProfileReferenceEvent.objects.get(reference=reference)
        self.assertEqual(reference.url, "https://www.linkedin.com/in/profile-person")
        self.assertEqual(response.json()["verification_status"], "unverified")
        self.assertEqual(event.actor, self.caller)
        self.assertTrue(event.created_at)
        self.assertEqual(event.new_source, "Provided by the prospect")
        self.assertEqual(self.lead.stage, Lead.Stage.DISCOVERED)

    def test_only_https_links_on_selected_platform_domains_are_accepted(self):
        self.client.force_login(self.caller)
        invalid = [
            ("linkedin", "http://www.linkedin.com/in/person"),
            ("linkedin", "https://linkedin.com.attacker.test/in/person"),
            ("linkedin", "https://www.instagram.com/person/"),
            ("facebook", "https://facebook.com/"),
            ("linkedin", "https://user@www.linkedin.com/in/person"),
        ]
        responses = [self.add_reference(platform=platform, url=url) for platform, url in invalid]
        self.assertTrue(
            all(response.status_code == status.HTTP_400_BAD_REQUEST for response in responses)
        )
        self.assertEqual(LeadProfileReference.objects.count(), 0)

    def test_duplicate_canonical_url_is_rejected(self):
        self.client.force_login(self.caller)
        first = self.add_reference()
        duplicate = self.add_reference(url="https://linkedin.com/in/profile-person/?ref=another")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(LeadProfileReference.objects.count(), 1)

    def test_correction_preserves_original_url_source_and_actor_history(self):
        self.client.force_login(self.caller)
        created = self.add_reference()
        reference_id = created.json()["id"]
        self.client.force_login(self.manager)
        corrected = self.client.post(
            f"/api/profile-references/{reference_id}/corrections/",
            {
                "platform": "instagram",
                "url": "https://www.instagram.com/profile.person/",
                "source": "Confirmed from company website",
                "reason": "The original link was the wrong person.",
            },
            content_type="application/json",
        )
        self.assertEqual(corrected.status_code, status.HTTP_200_OK, corrected.content)
        reference = LeadProfileReference.objects.get(pk=reference_id)
        event = reference.history.order_by("created_at", "id").last()
        self.assertEqual(reference.url, "https://www.instagram.com/profile.person")
        self.assertEqual(event.previous_url, "https://www.linkedin.com/in/profile-person")
        self.assertEqual(event.previous_source, "Provided by the prospect")
        self.assertEqual(event.actor, self.manager)
        self.assertEqual(event.reason, "The original link was the wrong person.")

    def test_profile_access_follows_existing_lead_visibility(self):
        self.client.force_login(self.caller)
        own_add = self.add_reference()
        denied_add = self.add_reference(lead=self.other_lead)
        self.client.force_login(self.other_caller)
        denied_correction = self.client.post(
            f"/api/profile-references/{own_add.json()['id']}/corrections/",
            {
                "platform": "linkedin",
                "url": "https://www.linkedin.com/in/another-person",
                "source": "New source",
                "reason": "Correction",
            },
            content_type="application/json",
        )
        self.assertEqual(own_add.status_code, status.HTTP_201_CREATED)
        self.assertEqual(denied_add.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(denied_correction.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_login(self.researcher)
        researcher_read = self.client.get(f"/api/leads/{self.lead.pk}/profiles/")
        self.assertEqual(researcher_read.status_code, status.HTTP_403_FORBIDDEN)
