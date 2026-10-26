"""Transactional assignment operation shared by API and future assignment strategies."""

from django.db import transaction
from rest_framework.exceptions import APIException, NotFound

from core.events import assignment_committed, stage_committed
from core.followup_service import transfer_pending_follow_ups
from core.models import Lead, LeadAssignmentHistory, LeadStageHistory, User


class AssignmentConflict(APIException):
    status_code = 409
    default_detail = "The lead owner changed. Refresh the lead and try again."
    default_code = "assignment_conflict"


class UnchangedAssignment(APIException):
    status_code = 409
    default_detail = "The lead is already assigned to that caller."
    default_code = "unchanged_assignment"


class StageConflict(APIException):
    status_code = 409
    default_detail = "The lead stage changed. Refresh the lead and try again."
    default_code = "stage_conflict"


class UnchangedStage(APIException):
    status_code = 409
    default_detail = "The lead is already in that stage."
    default_code = "unchanged_stage"


def notify_assignment_committed(history: LeadAssignmentHistory) -> None:
    """Publish the durable ownership event after its transaction commits."""
    transaction.on_commit(
        lambda: assignment_committed.send(
            sender=LeadAssignmentHistory,
            history_id=history.pk,
        )
    )


@transaction.atomic
def assign_lead(
    *,
    lead_id: int,
    target: User | None,
    expected_owner_id: int | None,
    actor: User,
    reason: str,
) -> tuple[Lead, LeadAssignmentHistory]:
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    if lead.owner_id != expected_owner_id:
        raise AssignmentConflict()
    if lead.owner_id == (target.pk if target else None):
        raise UnchangedAssignment()
    previous_owner = lead.owner
    lead.owner = target
    lead.save(update_fields=["owner", "updated_at"])
    transfer_pending_follow_ups(lead=lead, assigned_to=target or actor, actor=actor)
    history = LeadAssignmentHistory.objects.create(
        lead=lead,
        previous_owner=previous_owner,
        new_owner=target,
        assigned_by=actor,
        reason=reason.strip(),
    )
    notify_assignment_committed(history)
    return lead, history


@transaction.atomic
def transition_lead(
    *,
    lead_id: int,
    target_stage: str,
    expected_stage: str,
    actor: User,
    reason: str,
) -> tuple[Lead, LeadStageHistory]:
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    if lead.stage != expected_stage:
        raise StageConflict()
    if lead.stage == target_stage:
        raise UnchangedStage()
    previous_stage = lead.stage
    lead.stage = target_stage
    lead.save(update_fields=["stage", "updated_at"])
    history = LeadStageHistory.objects.create(
        lead=lead,
        previous_stage=previous_stage,
        new_stage=target_stage,
        changed_by=actor,
        reason=reason.strip(),
    )
    transaction.on_commit(
        lambda: stage_committed.send(
            sender=LeadStageHistory,
            history_id=history.pk,
        )
    )
    return lead, history
