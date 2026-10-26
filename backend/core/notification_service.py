"""Create deduplicated, recipient-scoped in-app notifications."""

from django.utils import timezone

from core.models import (
    FollowUp,
    FollowUpEvent,
    LeadAssignmentHistory,
    Notification,
    User,
)


def notify_assignment(history: LeadAssignmentHistory) -> Notification | None:
    """Notify only the newly assigned caller; an unassignment has no recipient."""
    if history.new_owner_id is None:
        return None
    notification, _created = Notification.objects.get_or_create(
        event_key=f"assignment:{history.pk}",
        defaults={
            "recipient": history.new_owner,
            "kind": Notification.Kind.ASSIGNMENT,
            "summary": "A lead was assigned to you.",
            "lead_id": history.lead_id,
        },
    )
    return notification


def notify_follow_up_event(event: FollowUpEvent) -> Notification | None:
    follow_up = event.follow_up
    if event.kind in (
        FollowUpEvent.Kind.CREATED,
        FollowUpEvent.Kind.RESCHEDULED,
        FollowUpEvent.Kind.REASSIGNED,
    ):
        recipient = event.new_assignee
        if event.kind == FollowUpEvent.Kind.CREATED:
            summary = "A follow-up was scheduled for one of your leads."
        elif event.kind == FollowUpEvent.Kind.RESCHEDULED:
            summary = "A follow-up on one of your leads was rescheduled."
        else:
            summary = "A follow-up was assigned to you."
    else:
        recipient = follow_up.created_by
        if recipient.pk == event.actor_id:
            return None
        summary = (
            "A follow-up on one of your leads was completed."
            if event.kind == FollowUpEvent.Kind.COMPLETED
            else "A follow-up on one of your leads was cancelled."
        )

    if event.kind in (
        FollowUpEvent.Kind.RESCHEDULED,
        FollowUpEvent.Kind.COMPLETED,
        FollowUpEvent.Kind.CANCELLED,
    ):
        Notification.objects.filter(
            follow_up=follow_up, kind=Notification.Kind.OVERDUE, read_at__isnull=True
        ).update(read_at=timezone.now())

    notification, _created = Notification.objects.get_or_create(
        event_key=f"follow-up-event:{event.pk}",
        defaults={
            "recipient": recipient,
            "kind": Notification.Kind.FOLLOW_UP,
            "summary": summary,
            "lead_id": follow_up.lead_id,
            "follow_up": follow_up,
        },
    )
    return notification


def create_overdue_notifications(user: User) -> int:
    """Materialize overdue alerts on inbox access; unique keys make refreshes idempotent."""
    due_follow_ups = FollowUp.objects.filter(
        assigned_to=user,
        status=FollowUp.Status.SCHEDULED,
        due_at__lt=timezone.now(),
    ).select_related("lead")
    created = 0
    for follow_up in due_follow_ups:
        _notification, was_created = Notification.objects.get_or_create(
            event_key=f"follow-up-overdue:{follow_up.pk}:{follow_up.due_at.isoformat()}",
            defaults={
                "recipient": user,
                "kind": Notification.Kind.OVERDUE,
                "summary": "A scheduled follow-up is overdue.",
                "lead_id": follow_up.lead_id,
                "follow_up": follow_up,
            },
        )
        created += int(was_created)
    return created
