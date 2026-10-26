"""Transactional human qualification decisions; stages and handoff readiness stay separate."""

from django.db import transaction
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from core.activity_service import assert_lead_access
from core.models import Lead, QualificationDecision, User


class QualificationConflict(APIException):
    status_code = 409
    default_detail = "The qualification decision changed. Refresh and try again."
    default_code = "qualification_conflict"


@transaction.atomic
def record_qualification_decision(
    *,
    lead_id: int,
    actor: User,
    expected_decision_id: int | None,
    decision: str,
    reason: str,
    evidence_reference: str = "",
) -> QualificationDecision:
    if actor.role not in (User.Role.ADMIN, User.Role.MANAGER):
        raise PermissionDenied("Only managers and admins may record qualification decisions.")
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    assert_lead_access(lead, actor)

    current = lead.qualification_decisions.order_by("-created_at", "-id").first()
    if (current.pk if current else None) != expected_decision_id:
        raise QualificationConflict()
    if not reason.strip():
        raise ValidationError({"reason": "A reason is required."})
    if decision != QualificationDecision.Decision.WITHDRAWN and not evidence_reference.strip():
        raise ValidationError({"evidence_reference": "Add a source or evidence reference."})
    if decision == QualificationDecision.Decision.WITHDRAWN and (
        current is None or current.decision == QualificationDecision.Decision.WITHDRAWN
    ):
        raise ValidationError(
            {"decision": "There is no active qualification decision to withdraw."}
        )

    return QualificationDecision.objects.create(
        lead=lead,
        decision=decision,
        reason=reason.strip(),
        evidence_reference=evidence_reference.strip(),
        decided_by=actor,
    )
