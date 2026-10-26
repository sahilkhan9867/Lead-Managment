"""Transactional assignment operation shared by API and future assignment strategies."""

from django.db import transaction
from rest_framework.exceptions import APIException, NotFound

from core.events import assignment_committed
from core.models import Lead, LeadAssignmentHistory, User


class AssignmentConflict(APIException):
    status_code = 409
    default_detail = "The lead owner changed. Refresh the lead and try again."
    default_code = "assignment_conflict"


class UnchangedAssignment(APIException):
    status_code = 409
    default_detail = "The lead is already assigned to that caller."
    default_code = "unchanged_assignment"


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
    history = LeadAssignmentHistory.objects.create(
        lead=lead,
        previous_owner=previous_owner,
        new_owner=target,
        assigned_by=actor,
        reason=reason.strip(),
    )
    notify_assignment_committed(history)
    return lead, history
