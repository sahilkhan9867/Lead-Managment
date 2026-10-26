import re

from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.activity_service import (
    append_note_correction,
    assert_lead_access,
    change_call_state,
    create_call,
)
from core.assignment_service import (
    assign_lead,
    notify_assignment_committed,
    transition_lead,
)
from core.duplicate_reviews import accessible_candidate_pairs
from core.followup_service import (
    change_follow_up_state,
    create_follow_up,
    reschedule_follow_up,
)
from core.import_service import (
    ImportFileError,
    _company_for,
    _mapped_data,
    inspect_rows,
    parse_upload,
    validate_mapping,
)
from core.lead_queries import apply_lead_filters
from core.models import (
    CallActivity,
    CallActivityEvent,
    CallNoteCorrection,
    Company,
    DuplicateResolution,
    FollowUp,
    FollowUpEvent,
    ImportBatch,
    ImportRow,
    Lead,
    LeadAssignmentHistory,
    LeadProfileReference,
    LeadProfileReferenceEvent,
    LeadStageHistory,
    Notification,
    QualificationDecision,
    User,
)
from core.notification_service import create_overdue_notifications
from core.permissions import HasAnyRole, PermissionScopedQuerysetMixin
from core.profile_service import (
    add_profile_reference,
    canonical_profile_url,
    correct_profile_reference,
)
from core.qualification_service import record_qualification_decision
from core.serializers import (
    CompanySerializer,
    LeadCreateSerializer,
    LeadSerializer,
)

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

    def get_serializer_class(self):
        if self.request.method == "POST" and self.request.user.role in (
            User.Role.ADMIN,
            User.Role.MANAGER,
        ):
            return LeadCreateSerializer
        return LeadSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        lead = serializer.save()
        if lead.owner_id is not None:
            history = LeadAssignmentHistory.objects.create(
                lead=lead,
                previous_owner=None,
                new_owner=lead.owner,
                assigned_by=self.request.user,
                reason="Assigned when lead was created.",
            )
            notify_assignment_committed(history)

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


class AssigneeListView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN, User.Role.MANAGER]

    def get(self, _request):
        callers = User.objects.filter(is_active=True, role=User.Role.CALLER).order_by(
            "first_name", "last_name", "username", "id"
        )
        return Response(
            [
                {
                    "id": user.pk,
                    "username": user.username,
                    "display_name": user.get_full_name().strip() or user.username,
                }
                for user in callers
            ]
        )


class AssignmentRequestSerializer(serializers.Serializer):
    owner = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True, role=User.Role.CALLER), allow_null=True
    )
    expected_owner = serializers.IntegerField(allow_null=True, min_value=1)
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class LeadAssignmentView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN, User.Role.MANAGER]

    def post(self, request, pk: int):
        serializer = AssignmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lead, history = assign_lead(
            lead_id=pk,
            target=serializer.validated_data["owner"],
            expected_owner_id=serializer.validated_data["expected_owner"],
            actor=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(
            {
                "lead": LeadSerializer(lead).data,
                "history_id": history.pk,
                "notification_event": "assignment_committed",
            },
            status=status.HTTP_200_OK,
        )


class LeadAssignmentHistorySerializer(serializers.ModelSerializer):
    previous_owner_name = serializers.SerializerMethodField()
    new_owner_name = serializers.SerializerMethodField()
    assigned_by_name = serializers.SerializerMethodField()

    class Meta:
        model = LeadAssignmentHistory
        fields = [
            "id",
            "previous_owner",
            "previous_owner_name",
            "new_owner",
            "new_owner_name",
            "assigned_by",
            "assigned_by_name",
            "reason",
            "created_at",
        ]

    @staticmethod
    def _name(user):
        return user.get_full_name().strip() or user.username if user else "Unassigned"

    def get_previous_owner_name(self, event):
        return self._name(event.previous_owner)

    def get_new_owner_name(self, event):
        return self._name(event.new_owner)

    def get_assigned_by_name(self, event):
        return self._name(event.assigned_by)


class LeadAssignmentHistoryView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request, pk: int):
        lead = get_object_or_404(Lead, pk=pk)
        if request.user.role == User.Role.CALLER and lead.owner_id != request.user.pk:
            raise PermissionDenied("You can only view history for leads assigned to you.")
        history = LeadAssignmentHistory.objects.filter(lead=lead).select_related(
            "previous_owner", "new_owner", "assigned_by"
        )
        return Response(LeadAssignmentHistorySerializer(history, many=True).data)


class LeadStageHistorySerializer(serializers.ModelSerializer):
    previous_stage_label = serializers.CharField(
        source="get_previous_stage_display", read_only=True
    )
    new_stage_label = serializers.CharField(source="get_new_stage_display", read_only=True)
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = LeadStageHistory
        fields = [
            "id",
            "previous_stage",
            "previous_stage_label",
            "new_stage",
            "new_stage_label",
            "changed_by",
            "changed_by_name",
            "reason",
            "created_at",
        ]

    def get_changed_by_name(self, event):
        return event.changed_by.get_full_name().strip() or event.changed_by.username


class LeadStageHistoryView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request, pk: int):
        lead = get_object_or_404(Lead, pk=pk)
        if request.user.role == User.Role.CALLER and lead.owner_id != request.user.pk:
            raise PermissionDenied("You can only view history for leads assigned to you.")
        history = LeadStageHistory.objects.filter(lead=lead).select_related("changed_by")
        return Response(LeadStageHistorySerializer(history, many=True).data)


class StageTransitionRequestSerializer(serializers.Serializer):
    expected_stage = serializers.ChoiceField(choices=Lead.Stage.choices)
    new_stage = serializers.ChoiceField(choices=Lead.Stage.choices)
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class LeadStageTransitionView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = [User.Role.ADMIN, User.Role.MANAGER]

    def post(self, request, pk: int):
        serializer = StageTransitionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lead, history = transition_lead(
            lead_id=pk,
            target_stage=serializer.validated_data["new_stage"],
            expected_stage=serializer.validated_data["expected_stage"],
            actor=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(
            {"lead": LeadSerializer(lead).data, "history_id": history.pk},
            status=status.HTTP_200_OK,
        )


class QualificationDecisionSerializer(serializers.ModelSerializer):
    decided_by_name = serializers.SerializerMethodField()

    class Meta:
        model = QualificationDecision
        fields = [
            "id",
            "decision",
            "reason",
            "evidence_reference",
            "decided_by",
            "decided_by_name",
            "created_at",
        ]

    def get_decided_by_name(self, decision):
        user = decision.decided_by
        return user.get_full_name().strip() or user.username


class QualificationDecisionInputSerializer(serializers.Serializer):
    expected_decision_id = serializers.IntegerField(allow_null=True, min_value=1)
    decision = serializers.ChoiceField(choices=QualificationDecision.Decision.choices)
    reason = serializers.CharField(min_length=1, max_length=1000, trim_whitespace=True)
    evidence_reference = serializers.CharField(
        required=False, allow_blank=True, max_length=1000, trim_whitespace=True
    )

    def validate(self, attrs):
        if (
            attrs["decision"] != QualificationDecision.Decision.WITHDRAWN
            and not attrs.get("evidence_reference", "").strip()
        ):
            raise serializers.ValidationError(
                {"evidence_reference": "Add a source or evidence reference."}
            )
        return attrs


class LeadQualificationView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request, pk: int):
        lead = get_object_or_404(Lead, pk=pk)
        assert_lead_access(lead, request.user)
        history = lead.qualification_decisions.select_related("decided_by").all()
        latest = history.first()
        return Response(
            {
                "current": QualificationDecisionSerializer(latest).data if latest else None,
                "history": QualificationDecisionSerializer(history, many=True).data,
                "handoff_readiness": "not_assessed",
            }
        )

    def post(self, request, pk: int):
        serializer = QualificationDecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = record_qualification_decision(
            lead_id=pk,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            QualificationDecisionSerializer(record).data,
            status=status.HTTP_201_CREATED,
        )


class ProfileReferenceEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = LeadProfileReferenceEvent
        fields = [
            "id",
            "kind",
            "previous_platform",
            "new_platform",
            "previous_url",
            "new_url",
            "previous_source",
            "new_source",
            "reason",
            "actor",
            "actor_name",
            "created_at",
        ]

    def get_actor_name(self, event):
        user = event.actor
        return user.get_full_name().strip() or user.username


class ProfileReferenceSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    history = ProfileReferenceEventSerializer(many=True, read_only=True)
    verification_status = serializers.SerializerMethodField()

    class Meta:
        model = LeadProfileReference
        fields = [
            "id",
            "lead",
            "platform",
            "url",
            "source",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
            "verification_status",
            "history",
        ]

    def get_created_by_name(self, reference):
        user = reference.created_by
        return user.get_full_name().strip() or user.username

    @staticmethod
    def get_verification_status(_reference):
        return "unverified"


class ProfileReferenceInputSerializer(serializers.Serializer):
    platform = serializers.ChoiceField(choices=LeadProfileReference.Platform.choices)
    url = serializers.URLField(max_length=1000)
    source = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)

    def validate(self, attrs):
        canonical, _normalized = canonical_profile_url(attrs["platform"], attrs["url"])
        attrs["url"] = canonical
        return attrs


class ProfileReferenceCorrectionSerializer(ProfileReferenceInputSerializer):
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class LeadProfileReferenceView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request, pk: int):
        lead = get_object_or_404(Lead, pk=pk)
        assert_lead_access(lead, request.user)
        references = (
            LeadProfileReference.objects.filter(lead=lead)
            .select_related("created_by")
            .prefetch_related("history__actor")
        )
        return Response(ProfileReferenceSerializer(references, many=True).data)

    def post(self, request, pk: int):
        serializer = ProfileReferenceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reference = add_profile_reference(
            lead_id=pk, actor=request.user, **serializer.validated_data
        )
        reference = (
            LeadProfileReference.objects.select_related("created_by")
            .prefetch_related("history__actor")
            .get(pk=reference.pk)
        )
        return Response(ProfileReferenceSerializer(reference).data, status=status.HTTP_201_CREATED)


class ProfileReferenceCorrectionView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        serializer = ProfileReferenceCorrectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reference = correct_profile_reference(
            reference_id=pk, actor=request.user, **serializer.validated_data
        )
        reference = (
            LeadProfileReference.objects.select_related("created_by")
            .prefetch_related("history__actor")
            .get(pk=reference.pk)
        )
        return Response(ProfileReferenceSerializer(reference).data)


class CallNoteCorrectionSerializer(serializers.ModelSerializer):
    corrected_by_name = serializers.SerializerMethodField()

    class Meta:
        model = CallNoteCorrection
        fields = ["id", "text", "reason", "corrected_by", "corrected_by_name", "created_at"]

    def get_corrected_by_name(self, correction):
        user = correction.corrected_by
        return user.get_full_name().strip() or user.username


class CallActivityEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = CallActivityEvent
        fields = [
            "id",
            "kind",
            "previous_status",
            "new_status",
            "disposition",
            "reason",
            "actor",
            "actor_name",
            "created_at",
        ]

    def get_actor_name(self, event):
        return event.actor.get_full_name().strip() or event.actor.username


class CallActivitySerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    events = CallActivityEventSerializer(many=True, read_only=True)
    corrections = CallNoteCorrectionSerializer(many=True, read_only=True)

    class Meta:
        model = CallActivity
        fields = [
            "id",
            "call_at",
            "status",
            "disposition",
            "note",
            "created_by",
            "created_by_name",
            "created_at",
            "events",
            "corrections",
        ]

    def get_created_by_name(self, activity):
        user = activity.created_by
        return user.get_full_name().strip() or user.username


class CallActivityCreateSerializer(serializers.Serializer):
    call_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=CallActivity.Status.choices)
    disposition = serializers.ChoiceField(
        choices=CallActivity.Disposition.choices, required=False, allow_blank=True, default=""
    )
    note = serializers.CharField(
        required=False, allow_blank=True, max_length=2000, trim_whitespace=True, default=""
    )

    def validate(self, attrs):
        status_value = attrs["status"]
        disposition = attrs.get("disposition", "")
        if status_value == CallActivity.Status.COMPLETED and not disposition:
            raise serializers.ValidationError({"disposition": "Choose the call disposition."})
        if status_value != CallActivity.Status.COMPLETED and disposition:
            raise serializers.ValidationError(
                {"disposition": "Disposition is set when the call is completed."}
            )
        return attrs


class CallStateChangeSerializer(serializers.Serializer):
    expected_status = serializers.ChoiceField(choices=[CallActivity.Status.SCHEDULED])
    new_status = serializers.ChoiceField(
        choices=[CallActivity.Status.COMPLETED, CallActivity.Status.CANCELLED]
    )
    disposition = serializers.ChoiceField(
        choices=CallActivity.Disposition.choices, required=False, allow_blank=True, default=""
    )
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)

    def validate(self, attrs):
        disposition = attrs.get("disposition", "")
        if attrs["new_status"] == CallActivity.Status.COMPLETED and not disposition:
            raise serializers.ValidationError({"disposition": "Choose the call disposition."})
        if attrs["new_status"] == CallActivity.Status.CANCELLED and disposition:
            raise serializers.ValidationError(
                {"disposition": "Cancelled calls do not have a disposition."}
            )
        return attrs


class CallNoteCorrectionInputSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=1, max_length=2000, trim_whitespace=True)
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500, trim_whitespace=True
    )


class CallActivityPagination(PageNumberPagination):
    page_size = 25


class LeadCallActivityView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get_lead(self, request, pk):
        lead = get_object_or_404(Lead, pk=pk)
        assert_lead_access(lead, request.user)
        return lead

    def get(self, request, pk: int):
        lead = self.get_lead(request, pk)
        queryset = (
            CallActivity.objects.filter(lead=lead)
            .select_related("created_by")
            .prefetch_related("events__actor", "corrections__corrected_by")
        )
        paginator = CallActivityPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(CallActivitySerializer(page, many=True).data)

    def post(self, request, pk: int):
        lead = self.get_lead(request, pk)
        serializer = CallActivityCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity = create_call(lead_id=lead.pk, actor=request.user, **serializer.validated_data)
        activity = (
            CallActivity.objects.filter(pk=activity.pk)
            .select_related("created_by")
            .prefetch_related("events__actor", "corrections__corrected_by")
            .get()
        )
        return Response(CallActivitySerializer(activity).data, status=status.HTTP_201_CREATED)


class CallActivityStateView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        activity = get_object_or_404(CallActivity.objects.select_related("lead"), pk=pk)
        assert_lead_access(activity.lead, request.user)
        serializer = CallStateChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity = change_call_state(
            activity_id=pk, actor=request.user, **serializer.validated_data
        )
        activity = (
            CallActivity.objects.filter(pk=activity.pk)
            .select_related("created_by")
            .prefetch_related("events__actor", "corrections__corrected_by")
            .get()
        )
        return Response(CallActivitySerializer(activity).data)


class CallNoteCorrectionView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        activity = get_object_or_404(CallActivity.objects.select_related("lead"), pk=pk)
        assert_lead_access(activity.lead, request.user)
        serializer = CallNoteCorrectionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        correction = append_note_correction(
            activity_id=pk,
            actor=request.user,
            **serializer.validated_data,
        )
        correction = CallNoteCorrection.objects.select_related("corrected_by").get(pk=correction.pk)
        return Response(
            CallNoteCorrectionSerializer(correction).data, status=status.HTTP_201_CREATED
        )


class OffsetDateTimeField(serializers.DateTimeField):
    """Require an explicit offset so UTC conversion never depends on server locale."""

    def to_internal_value(self, value):
        if isinstance(value, str):
            has_offset = value.endswith("Z") or re.search(r"[+-]\d{2}:\d{2}$", value)
            if not has_offset:
                raise serializers.ValidationError("Include the browser timezone offset.")
        elif not timezone.is_aware(value):
            raise serializers.ValidationError("Include the browser timezone offset.")
        return super().to_internal_value(value)


class FollowUpEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()
    previous_assignee_name = serializers.SerializerMethodField()
    new_assignee_name = serializers.SerializerMethodField()

    class Meta:
        model = FollowUpEvent
        fields = [
            "id",
            "kind",
            "previous_due_at",
            "new_due_at",
            "previous_assignee",
            "previous_assignee_name",
            "new_assignee",
            "new_assignee_name",
            "previous_status",
            "new_status",
            "reason",
            "actor",
            "actor_name",
            "created_at",
        ]

    @staticmethod
    def _name(user):
        return (user.get_full_name().strip() or user.username) if user else "Unassigned"

    def get_actor_name(self, event):
        return self._name(event.actor)

    def get_previous_assignee_name(self, event):
        return self._name(event.previous_assignee)

    def get_new_assignee_name(self, event):
        return self._name(event.new_assignee)


class FollowUpSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    history = FollowUpEventSerializer(source="events", many=True, read_only=True)

    class Meta:
        model = FollowUp
        fields = [
            "id",
            "lead",
            "due_at",
            "assigned_to",
            "assigned_to_name",
            "status",
            "created_by",
            "created_by_name",
            "created_at",
            "is_overdue",
            "history",
        ]

    def get_assigned_to_name(self, follow_up):
        user = follow_up.assigned_to
        return user.get_full_name().strip() or user.username

    def get_created_by_name(self, follow_up):
        user = follow_up.created_by
        return user.get_full_name().strip() or user.username

    def get_is_overdue(self, follow_up):
        return follow_up.status == FollowUp.Status.SCHEDULED and timezone.now() > follow_up.due_at


ACTIVE_FOLLOW_UP_ROLES = [User.Role.CALLER, User.Role.MANAGER, User.Role.ADMIN]


class FollowUpCreateSerializer(serializers.Serializer):
    due_at = OffsetDateTimeField()
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True, role__in=ACTIVE_FOLLOW_UP_ROLES)
    )
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500, trim_whitespace=True
    )


class FollowUpRescheduleSerializer(serializers.Serializer):
    expected_due_at = OffsetDateTimeField()
    due_at = OffsetDateTimeField()
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class FollowUpStateSerializer(serializers.Serializer):
    expected_status = serializers.ChoiceField(choices=[FollowUp.Status.SCHEDULED])
    new_status = serializers.ChoiceField(
        choices=[FollowUp.Status.COMPLETED, FollowUp.Status.CANCELLED]
    )
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class FollowUpPagination(PageNumberPagination):
    page_size = 25


def follow_up_queryset():
    return FollowUp.objects.select_related("assigned_to", "created_by").prefetch_related(
        "events__actor", "events__previous_assignee", "events__new_assignee"
    )


class FollowUpAssigneeChoicesView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request, pk: int):
        lead = get_object_or_404(Lead, pk=pk)
        assert_lead_access(lead, request.user)
        if lead.owner_id:
            assignees = User.objects.filter(pk=lead.owner_id, is_active=True, role=User.Role.CALLER)
        elif request.user.role in (User.Role.ADMIN, User.Role.MANAGER):
            assignees = User.objects.filter(
                is_active=True, role__in=[User.Role.ADMIN, User.Role.MANAGER]
            )
        else:
            assignees = User.objects.none()
        return Response(
            [
                {
                    "id": user.pk,
                    "username": user.username,
                    "display_name": user.get_full_name().strip() or user.username,
                    "role": user.role,
                }
                for user in assignees.order_by("first_name", "last_name", "username", "id")
            ]
        )


class LeadFollowUpView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get_lead(self, request, pk):
        lead = get_object_or_404(Lead, pk=pk)
        assert_lead_access(lead, request.user)
        return lead

    def get(self, request, pk: int):
        lead = self.get_lead(request, pk)
        paginator = FollowUpPagination()
        page = paginator.paginate_queryset(
            follow_up_queryset().filter(lead=lead), request, view=self
        )
        return paginator.get_paginated_response(FollowUpSerializer(page, many=True).data)

    def post(self, request, pk: int):
        lead = self.get_lead(request, pk)
        serializer = FollowUpCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        follow_up = create_follow_up(
            lead_id=lead.pk,
            actor=request.user,
            **serializer.validated_data,
        )
        follow_up = follow_up_queryset().get(pk=follow_up.pk)
        return Response(FollowUpSerializer(follow_up).data, status=status.HTTP_201_CREATED)


class FollowUpRescheduleView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        serializer = FollowUpRescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        follow_up = reschedule_follow_up(
            follow_up_id=pk, actor=request.user, **serializer.validated_data
        )
        follow_up = follow_up_queryset().get(pk=follow_up.pk)
        return Response(FollowUpSerializer(follow_up).data)


class FollowUpStateView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        serializer = FollowUpStateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        follow_up = change_follow_up_state(
            follow_up_id=pk, actor=request.user, **serializer.validated_data
        )
        follow_up = follow_up_queryset().get(pk=follow_up.pk)
        return Response(FollowUpSerializer(follow_up).data)


class NotificationSerializer(serializers.ModelSerializer):
    lead_id = serializers.IntegerField(read_only=True, allow_null=True)
    follow_up_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = ["id", "kind", "summary", "lead_id", "follow_up_id", "created_at", "read_at"]


class NotificationListView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def get(self, request):
        create_overdue_notifications(request.user)
        notifications = Notification.objects.filter(recipient=request.user)[:100]
        unread_count = Notification.objects.filter(
            recipient=request.user, read_at__isnull=True
        ).count()
        return Response(
            {
                "unread_count": unread_count,
                "results": NotificationSerializer(notifications, many=True).data,
            }
        )


class NotificationReadView(APIView):
    permission_classes = [HasAnyRole]
    allowed_roles = LEAD_EDIT_ROLES

    def post(self, request, pk: int):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(NotificationSerializer(notification).data)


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
