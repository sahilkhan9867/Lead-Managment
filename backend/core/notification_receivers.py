"""Bridge committed domain activity to private inbox notifications."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from core.events import assignment_committed
from core.models import FollowUpEvent, LeadAssignmentHistory
from core.notification_service import notify_assignment, notify_follow_up_event


@receiver(assignment_committed, dispatch_uid="core.assignment_notification")
def assignment_notification(sender, history_id: int, **_kwargs) -> None:
    try:
        history = LeadAssignmentHistory.objects.select_related("new_owner").get(pk=history_id)
    except LeadAssignmentHistory.DoesNotExist:
        return
    notify_assignment(history)


@receiver(post_save, sender=FollowUpEvent, dispatch_uid="core.follow_up_notification")
def follow_up_notification(sender, instance: FollowUpEvent, created: bool, **_kwargs) -> None:
    if created:
        notify_follow_up_event(instance)
