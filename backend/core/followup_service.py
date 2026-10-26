"""Timezone-aware, permission-scoped follow-up operations and immutable history."""

from datetime import datetime

from django.db import transaction
from rest_framework.exceptions import APIException, NotFound, ValidationError

from core.activity_service import assert_lead_access
from core.models import FollowUp, FollowUpEvent, Lead, User


class FollowUpConflict(APIException):
    status_code = 409
    default_detail = "The follow-up changed. Refresh it and try again."
    default_code = "follow_up_conflict"


def validate_assignee(lead: Lead, assignee: User, actor: User) -> None:
    if not assignee.is_active:
        raise ValidationError({"assigned_to": "Choose an active user."})
    if lead.owner_id:
        if assignee.pk != lead.owner_id or assignee.role != User.Role.CALLER:
            raise ValidationError(
                {
                    "Assigned-lead follow-ups must belong to its current caller owner."
                }
            )
    elif actor.role not in (User.Role.ADMIN, User.Role.MANAGER) or assignee.role not in (
        User.Role.ADMIN,
        User.Role.MANAGER,
    ):
        raise ValidationError(
            {"assigned_to": "Follow-ups for unassigned leads must belong to a manager or admin."}
        )


def _lock_lead(lead_id: int, actor: User) -> Lead:
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    assert_lead_access(lead, actor)
    return lead


@transaction.atomic
def create_follow_up(
    *, lead_id: int, actor: User, due_at: datetime, assigned_to: User, reason: str = ""
) -> FollowUp:
    lead = _lock_lead(lead_id, actor)
    validate_assignee(lead, assigned_to, actor)
    follow_up = FollowUp.objects.create(
        lead=lead,
        due_at=due_at,
        assigned_to=assigned_to,
        created_by=actor,
    )
    FollowUpEvent.objects.create(
        follow_up=follow_up,
        kind=FollowUpEvent.Kind.CREATED,
        new_due_at=due_at,
        new_assignee=assigned_to,
        new_status=FollowUp.Status.SCHEDULED,
        reason=reason.strip(),
        actor=actor,
    )
    return follow_up


def _lock_follow_up(follow_up_id: int, actor: User) -> tuple[Lead, FollowUp]:
    lead_id = FollowUp.objects.filter(pk=follow_up_id).values_list("lead_id", flat=True).first()
    if lead_id is None:
        raise NotFound("Follow-up not found.")
    lead = _lock_lead(lead_id, actor)
    try:
        follow_up = FollowUp.objects.select_for_update().get(pk=follow_up_id)
    except FollowUp.DoesNotExist as exc:
        raise NotFound("Follow-up not found.") from exc
    return lead, follow_up


@transaction.atomic
def reschedule_follow_up(
    *, follow_up_id: int, actor: User, expected_due_at: datetime, due_at: datetime, reason: str
) -> FollowUp:
    lead, follow_up = _lock_follow_up(follow_up_id, actor)
    if follow_up.status != FollowUp.Status.SCHEDULED or follow_up.due_at != expected_due_at:
        raise FollowUpConflict()
    previous_due_at = follow_up.due_at
    follow_up.due_at = due_at
    follow_up.save(update_fields=["due_at"])
    FollowUpEvent.objects.create(
        follow_up=follow_up,
        kind=FollowUpEvent.Kind.RESCHEDULED,
        previous_due_at=previous_due_at,
        new_due_at=due_at,
        previous_assignee=follow_up.assigned_to,
        new_assignee=follow_up.assigned_to,
        previous_status=FollowUp.Status.SCHEDULED,
        new_status=FollowUp.Status.SCHEDULED,
        reason=reason.strip(),
        actor=actor,
    )
    return follow_up


@transaction.atomic
def change_follow_up_state(
    *, follow_up_id: int, actor: User, expected_status: str, new_status: str, reason: str
) -> FollowUp:
    _lead, follow_up = _lock_follow_up(follow_up_id, actor)
    if follow_up.status != expected_status or follow_up.status != FollowUp.Status.SCHEDULED:
        raise FollowUpConflict()
    previous_status = follow_up.status
    follow_up.status = new_status
    follow_up.save(update_fields=["status"])
    FollowUpEvent.objects.create(
        follow_up=follow_up,
        kind=(
            FollowUpEvent.Kind.COMPLETED
            if new_status == FollowUp.Status.COMPLETED
            else FollowUpEvent.Kind.CANCELLED
        ),
        previous_due_at=follow_up.due_at,
        new_due_at=follow_up.due_at,
        previous_assignee=follow_up.assigned_to,
        new_assignee=follow_up.assigned_to,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason.strip(),
        actor=actor,
    )
    return follow_up


@transaction.atomic
def transfer_pending_follow_ups(*, lead: Lead, assigned_to: User, actor: User) -> int:
    """Keep pending follow-ups with the lead's authorized owner, preserving transfer history."""
    count = 0
    for follow_up in FollowUp.objects.select_for_update().filter(
        lead=lead, status=FollowUp.Status.SCHEDULED
    ):
        if follow_up.assigned_to_id == assigned_to.pk:
            continue
        previous_assignee = follow_up.assigned_to
        follow_up.assigned_to = assigned_to
        follow_up.save(update_fields=["assigned_to"])
        FollowUpEvent.objects.create(
            follow_up=follow_up,
            kind=FollowUpEvent.Kind.REASSIGNED,
            previous_due_at=follow_up.due_at,
            new_due_at=follow_up.due_at,
            previous_assignee=previous_assignee,
            new_assignee=assigned_to,
            previous_status=FollowUp.Status.SCHEDULED,
            new_status=FollowUp.Status.SCHEDULED,
            reason="Automatically transferred after lead reassignment.",
            actor=actor,
        )
        count += 1
    return count
