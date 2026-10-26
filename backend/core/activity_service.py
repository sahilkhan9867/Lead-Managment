"""Transactional, attributed call activity and correction operations."""

from django.db import transaction
from rest_framework.exceptions import APIException, NotFound, PermissionDenied

from core.models import CallActivity, CallActivityEvent, CallNoteCorrection, Lead, User


class CallStateConflict(APIException):
    status_code = 409
    default_detail = "The call state changed. Refresh the activity and try again."
    default_code = "call_state_conflict"


def assert_lead_access(lead: Lead, actor: User) -> None:
    if actor.role in (User.Role.ADMIN, User.Role.MANAGER):
        return
    if actor.role != User.Role.CALLER or lead.owner_id != actor.pk:
        raise PermissionDenied("You can only access calls for leads assigned to you.")


@transaction.atomic
def create_call(*, lead_id: int, actor, call_at, status: str, disposition: str, note: str):
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    assert_lead_access(lead, actor)
    activity = CallActivity.objects.create(
        lead=lead,
        call_at=call_at,
        status=status,
        disposition=disposition,
        note=note.strip(),
        created_by=actor,
    )
    CallActivityEvent.objects.create(
        activity=activity,
        kind=CallActivityEvent.Kind.CREATED,
        new_status=status,
        disposition=disposition,
        actor=actor,
    )
    return activity


@transaction.atomic
def change_call_state(
    *,
    activity_id: int,
    actor,
    expected_status: str,
    new_status: str,
    disposition: str,
    reason: str,
):
    lead_id = CallActivity.objects.filter(pk=activity_id).values_list("lead_id", flat=True).first()
    if lead_id is None:
        raise NotFound("Call activity not found.")
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
        activity = CallActivity.objects.select_for_update().get(pk=activity_id)
    except (Lead.DoesNotExist, CallActivity.DoesNotExist) as exc:
        raise NotFound("Call activity not found.") from exc
    assert_lead_access(lead, actor)
    if activity.status != expected_status or activity.status != CallActivity.Status.SCHEDULED:
        raise CallStateConflict()
    previous_status = activity.status
    activity.status = new_status
    activity.disposition = disposition
    activity.save(update_fields=["status", "disposition"])
    CallActivityEvent.objects.create(
        activity=activity,
        kind=CallActivityEvent.Kind.STATE_CHANGED,
        previous_status=previous_status,
        new_status=new_status,
        disposition=disposition,
        reason=reason.strip(),
        actor=actor,
    )
    return activity


@transaction.atomic
def append_note_correction(*, activity_id: int, actor, text: str, reason: str = ""):
    lead_id = CallActivity.objects.filter(pk=activity_id).values_list("lead_id", flat=True).first()
    if lead_id is None:
        raise NotFound("Call activity not found.")
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
        activity = CallActivity.objects.select_for_update().get(pk=activity_id)
    except (Lead.DoesNotExist, CallActivity.DoesNotExist) as exc:
        raise NotFound("Call activity not found.") from exc
    assert_lead_access(lead, actor)
    return CallNoteCorrection.objects.create(
        activity=activity,
        text=text.strip(),
        reason=reason.strip(),
        corrected_by=actor,
    )
