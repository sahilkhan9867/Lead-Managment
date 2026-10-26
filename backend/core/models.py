"""Application identity and role mapping."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q

from core.normalization import (
    normalize_domain,
    normalize_email,
    normalize_name,
    normalize_phone,
)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MANAGER = "manager", "Manager"
        CALLER = "caller", "Caller"
        RESEARCHER = "researcher", "Researcher"

    # Blank is intentional: provisioned users without an explicit role are denied.
    role = models.CharField(max_length=16, choices=Role.choices, blank=True, default="")

    def save(self, *args, **kwargs):
        if self.is_superuser and not self.role:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)


class Company(models.Model):
    name = models.CharField(max_length=255)
    normalized_name = models.CharField(max_length=255, db_index=True, editable=False)
    domain = models.CharField(max_length=253, blank=True, db_index=True)
    website = models.URLField(max_length=500, blank=True)
    industry = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["normalized_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(name=""),
                name="company_name_nonempty_ck",
            )
        ]
        indexes = [models.Index(fields=["city", "country"], name="company_location_idx")]

    def save(self, *args, **kwargs):
        self.name = " ".join(self.name.split())
        self.normalized_name = normalize_name(self.name)
        self.domain = normalize_domain(self.domain)
        self.industry = self.industry.strip()
        self.city = self.city.strip()
        self.country = self.country.strip()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "name" in update_fields:
            kwargs["update_fields"] = set(update_fields) | {"normalized_name"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Lead(models.Model):
    class Stage(models.TextChoices):
        DISCOVERED = "discovered", "Discovered"
        ENRICHMENT = "enrichment", "Enrichment"
        PROFILE_MATCHING = "profile_matching", "Profile Matching"
        PROFILE_VERIFICATION = "profile_verification", "Profile Verification"
        AI_ANALYSIS = "ai_analysis", "AI Analysis"
        LEAD_QUALIFICATION = "lead_qualification", "Lead Qualification"
        QUALIFIED = "qualified", "Qualified"
        NOT_RELEVANT = "not_relevant", "Not Relevant"
        READY_FOR_SALES_HANDOFF = "ready_for_sales_handoff", "Ready for Sales Handoff"

    contact_name = models.CharField(max_length=255)
    normalized_contact_name = models.CharField(max_length=255, db_index=True, editable=False)
    designation = models.CharField(max_length=160, blank=True)
    company = models.ForeignKey(
        Company,
        related_name="leads",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
    )
    business_email = models.EmailField(max_length=254, blank=True)
    normalized_email = models.CharField(max_length=254, blank=True, db_index=True, editable=False)
    phone = models.CharField(max_length=64, blank=True)
    normalized_phone = models.CharField(max_length=64, blank=True, db_index=True, editable=False)
    city = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=120, blank=True)
    industry = models.CharField(max_length=120, blank=True)
    source = models.CharField(max_length=255, blank=True)
    logistics_needs = models.TextField(blank=True)
    trade_lanes = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="owned_leads",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    stage = models.CharField(
        max_length=32,
        choices=Stage.choices,
        default=Stage.DISCOVERED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["normalized_contact_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    ~Q(contact_name="")
                    & (~Q(business_email="") | ~Q(phone="") | Q(company__isnull=False))
                ),
                name="lead_minimum_intake_ck",
            ),
            models.CheckConstraint(
                condition=Q(
                    stage__in=[
                        "discovered",
                        "enrichment",
                        "profile_matching",
                        "profile_verification",
                        "ai_analysis",
                        "lead_qualification",
                        "qualified",
                        "not_relevant",
                        "ready_for_sales_handoff",
                    ]
                ),
                name="lead_stage_valid_ck",
            ),
        ]
        indexes = [
            models.Index(fields=["company", "stage"], name="lead_company_stage_idx"),
            models.Index(fields=["owner", "stage"], name="lead_owner_stage_idx"),
        ]

    def save(self, *args, **kwargs):
        self.contact_name = " ".join(self.contact_name.split())
        self.normalized_contact_name = normalize_name(self.contact_name)
        self.business_email = normalize_email(self.business_email)
        self.normalized_email = self.business_email
        self.phone = normalize_phone(self.phone)
        self.normalized_phone = self.phone
        self.designation = self.designation.strip()
        self.city = self.city.strip()
        self.country = self.country.strip()
        self.industry = self.industry.strip()
        self.source = self.source.strip()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = set(update_fields)
            derived_fields = {
                "contact_name": "normalized_contact_name",
                "business_email": "normalized_email",
                "phone": "normalized_phone",
            }
            kwargs["update_fields"] = update_fields | {
                derived for source, derived in derived_fields.items() if source in update_fields
            }
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.contact_name


class LeadAssignmentHistory(models.Model):
    """Append-only ownership event; also provides the durable S15 notification hook."""

    lead = models.ForeignKey(Lead, related_name="assignment_history", on_delete=models.CASCADE)
    previous_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="lead_assignment_history_from",
        on_delete=models.PROTECT,
    )
    new_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="lead_assignment_history_to",
        on_delete=models.PROTECT,
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="lead_assignment_history_actor",
        on_delete=models.PROTECT,
    )
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["lead", "-created_at"], name="lead_assign_hist_idx")]


class LeadStageHistory(models.Model):
    lead = models.ForeignKey(Lead, related_name="stage_history", on_delete=models.CASCADE)
    previous_stage = models.CharField(max_length=32, choices=Lead.Stage.choices)
    new_stage = models.CharField(max_length=32, choices=Lead.Stage.choices)
    changed_by = models.ForeignKey(User, on_delete=models.PROTECT)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["lead", "-created_at"], name="lead_stage_hist_idx")]


class CallActivity(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Disposition(models.TextChoices):
        INTERESTED = "interested", "Interested"
        FOLLOW_UP = "follow_up", "Follow-up"
        NOT_INTERESTED = "not_interested", "Not Interested"

    lead = models.ForeignKey(Lead, related_name="calls", on_delete=models.CASCADE)
    call_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices)
    disposition = models.CharField(max_length=20, choices=Disposition.choices, blank=True)
    note = models.TextField(max_length=2000, blank=True)
    created_by = models.ForeignKey(User, related_name="created_calls", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-call_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        status="completed",
                        disposition__in=["interested", "follow_up", "not_interested"],
                    )
                    | Q(status__in=["scheduled", "cancelled"], disposition="")
                ),
                name="call_disposition_state_ck",
            )
        ]
        indexes = [models.Index(fields=["lead", "-call_at"], name="lead_call_date_idx")]


class CallActivityEvent(models.Model):
    class Kind(models.TextChoices):
        CREATED = "created", "Call recorded"
        STATE_CHANGED = "state_changed", "Call state changed"

    activity = models.ForeignKey(CallActivity, related_name="events", on_delete=models.CASCADE)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    previous_status = models.CharField(
        max_length=12, choices=CallActivity.Status.choices, blank=True
    )
    new_status = models.CharField(max_length=12, choices=CallActivity.Status.choices)
    disposition = models.CharField(
        max_length=20, choices=CallActivity.Disposition.choices, blank=True
    )
    reason = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(User, related_name="call_activity_events", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class QualificationDecision(models.Model):
    """Append-only human qualification decision and its supporting evidence pointer."""

    class Decision(models.TextChoices):
        QUALIFIED = "qualified", "Qualified"
        NOT_QUALIFIED = "not_qualified", "Not Qualified"
        WITHDRAWN = "withdrawn", "Withdrawn"

    lead = models.ForeignKey(Lead, related_name="qualification_decisions", on_delete=models.CASCADE)
    decision = models.CharField(max_length=16, choices=Decision.choices)
    reason = models.CharField(max_length=1000)
    evidence_reference = models.CharField(max_length=1000, blank=True)
    decided_by = models.ForeignKey(
        User, related_name="qualification_decisions", on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["lead", "-created_at"], name="lead_qualification_idx")]


class LeadProfileReference(models.Model):
    class Platform(models.TextChoices):
        LINKEDIN = "linkedin", "LinkedIn"
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"

    lead = models.ForeignKey(Lead, related_name="profile_references", on_delete=models.CASCADE)
    platform = models.CharField(max_length=16, choices=Platform.choices)
    url = models.URLField(max_length=1000)
    normalized_url = models.CharField(max_length=1000, editable=False)
    source = models.CharField(max_length=500)
    created_by = models.ForeignKey(
        User, related_name="added_profile_references", on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["lead", "normalized_url"], name="lead_profile_url_unique"
            )
        ]
        indexes = [models.Index(fields=["lead", "-created_at"], name="lead_profile_date_idx")]


class LeadProfileReferenceEvent(models.Model):
    class Kind(models.TextChoices):
        ADDED = "added", "Profile link added"
        CORRECTED = "corrected", "Profile link corrected"

    reference = models.ForeignKey(
        LeadProfileReference, related_name="history", on_delete=models.CASCADE
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    previous_platform = models.CharField(
        max_length=16, choices=LeadProfileReference.Platform.choices, blank=True
    )
    new_platform = models.CharField(max_length=16, choices=LeadProfileReference.Platform.choices)
    previous_url = models.URLField(max_length=1000, blank=True)
    new_url = models.URLField(max_length=1000)
    previous_source = models.CharField(max_length=500, blank=True)
    new_source = models.CharField(max_length=500)
    reason = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(
        User, related_name="profile_reference_events", on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class CallNoteCorrection(models.Model):
    activity = models.ForeignKey(CallActivity, related_name="corrections", on_delete=models.CASCADE)
    text = models.TextField(max_length=2000)
    reason = models.CharField(max_length=500, blank=True)
    corrected_by = models.ForeignKey(
        User, related_name="call_note_corrections", on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class FollowUp(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    lead = models.ForeignKey(Lead, related_name="follow_ups", on_delete=models.CASCADE)
    due_at = models.DateTimeField()
    assigned_to = models.ForeignKey(
        User, related_name="assigned_follow_ups", on_delete=models.PROTECT
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    created_by = models.ForeignKey(
        User, related_name="created_follow_ups", on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_at", "id"]
        indexes = [
            models.Index(fields=["status", "due_at"], name="followup_due_status_idx"),
            models.Index(fields=["lead", "due_at"], name="lead_followup_due_idx"),
        ]


class FollowUpEvent(models.Model):
    class Kind(models.TextChoices):
        CREATED = "created", "Follow-up scheduled"
        RESCHEDULED = "rescheduled", "Follow-up rescheduled"
        REASSIGNED = "reassigned", "Follow-up reassigned"
        COMPLETED = "completed", "Follow-up completed"
        CANCELLED = "cancelled", "Follow-up cancelled"

    follow_up = models.ForeignKey(FollowUp, related_name="events", on_delete=models.CASCADE)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    previous_due_at = models.DateTimeField(null=True, blank=True)
    new_due_at = models.DateTimeField()
    previous_assignee = models.ForeignKey(
        User, null=True, blank=True, related_name="followup_events_from", on_delete=models.PROTECT
    )
    new_assignee = models.ForeignKey(
        User, related_name="followup_events_to", on_delete=models.PROTECT
    )
    previous_status = models.CharField(max_length=12, choices=FollowUp.Status.choices, blank=True)
    new_status = models.CharField(max_length=12, choices=FollowUp.Status.choices)
    reason = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(User, related_name="followup_events_actor", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class Notification(models.Model):
    class Kind(models.TextChoices):
        ASSIGNMENT = "assignment", "Lead assignment"
        FOLLOW_UP = "follow_up", "Follow-up update"
        OVERDUE = "overdue", "Overdue follow-up"

    recipient = models.ForeignKey(User, related_name="notifications", on_delete=models.CASCADE)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    summary = models.CharField(max_length=240)
    lead = models.ForeignKey(
        Lead, related_name="notifications", null=True, blank=True, on_delete=models.SET_NULL
    )
    follow_up = models.ForeignKey(
        FollowUp,
        related_name="notifications",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    event_key = models.CharField(max_length=160, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["recipient", "read_at", "-created_at"], name="notif_recipient_read_idx"
            )
        ]


class DuplicateResolution(models.Model):
    """Manager-reviewed relationship between two intact lead records."""

    class Decision(models.TextChoices):
        LINKED = "linked", "Linked as related"
        NOT_DUPLICATE = "not_duplicate", "Not a duplicate"

    lead_low = models.ForeignKey(Lead, related_name="duplicate_pairs_low", on_delete=models.CASCADE)
    lead_high = models.ForeignKey(
        Lead, related_name="duplicate_pairs_high", on_delete=models.CASCADE
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    reason = models.CharField(max_length=500, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resolved_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["lead_low", "lead_high"], name="duplicate_pair_unique"),
            models.CheckConstraint(
                condition=Q(lead_low__lt=models.F("lead_high")), name="duplicate_pair_ordered_ck"
            ),
        ]
        indexes = [models.Index(fields=["decision", "resolved_at"], name="duplicate_decision_idx")]


class ImportBatch(models.Model):
    idempotency_key = models.UUIDField(unique=True)
    filename = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_count = models.PositiveIntegerField(default=0)
    rejected_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at", "-id"]


class ImportRow(models.Model):
    class Status(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        DUPLICATE = "duplicate", "Duplicate"

    batch = models.ForeignKey(ImportBatch, related_name="rows", on_delete=models.CASCADE)
    row_number = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices)
    reason = models.CharField(max_length=500, blank=True)
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["row_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "row_number"], name="import_row_number_unique"
            ),
        ]
