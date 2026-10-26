"""Manual-only profile reference operations with strict URL allowlisting."""

from urllib.parse import urlsplit, urlunsplit

from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, NotFound, ValidationError

from core.activity_service import assert_lead_access
from core.models import Lead, LeadProfileReference, LeadProfileReferenceEvent, User


class ProfileReferenceConflict(APIException):
    status_code = 409
    default_detail = "This profile URL is already linked to the lead, or changed concurrently."
    default_code = "profile_reference_conflict"


PLATFORM_HOSTS = {
    LeadProfileReference.Platform.LINKEDIN: ("linkedin.com",),
    LeadProfileReference.Platform.INSTAGRAM: ("instagram.com",),
    LeadProfileReference.Platform.FACEBOOK: ("facebook.com",),
}


def canonical_profile_url(platform: str, value: str) -> tuple[str, str]:
    url = value.strip()
    if not url or any(character.isspace() or ord(character) < 32 for character in url):
        raise ValidationError({"url": "Enter a valid HTTPS profile URL."})
    try:
        parts = urlsplit(url)
        hostname = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError as exc:
        raise ValidationError({"url": "Enter a valid HTTPS profile URL."}) from exc

    if (
        parts.scheme.lower() != "https"
        or not hostname
        or parts.username is not None
        or parts.password is not None
        or port not in (None, 443)
        or not parts.path.strip("/")
    ):
        raise ValidationError({"url": "Use an HTTPS link to a profile page."})

    roots = PLATFORM_HOSTS.get(platform)
    if roots is None or not any(
        hostname == root or hostname.endswith(f".{root}") for root in roots
    ):
        raise ValidationError(
            {"url": "The URL host does not match the selected approved platform."}
        )

    canonical_path = parts.path.rstrip("/") or "/"
    canonical = urlunsplit(("https", hostname, canonical_path, "", ""))
    normalized_host = hostname.removeprefix("www.")
    normalized = urlunsplit(("https", normalized_host, canonical_path, "", ""))
    return canonical, normalized


@transaction.atomic
def add_profile_reference(
    *, lead_id: int, actor: User, platform: str, url: str, source: str
) -> LeadProfileReference:
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
    except Lead.DoesNotExist as exc:
        raise NotFound("Lead not found.") from exc
    assert_lead_access(lead, actor)
    canonical, normalized = canonical_profile_url(platform, url)
    if LeadProfileReference.objects.filter(lead=lead, normalized_url=normalized).exists():
        raise ProfileReferenceConflict()
    try:
        with transaction.atomic():
            reference = LeadProfileReference.objects.create(
                lead=lead,
                platform=platform,
                url=canonical,
                normalized_url=normalized,
                source=source.strip(),
                created_by=actor,
            )
    except IntegrityError as exc:
        raise ProfileReferenceConflict() from exc
    LeadProfileReferenceEvent.objects.create(
        reference=reference,
        kind=LeadProfileReferenceEvent.Kind.ADDED,
        new_platform=platform,
        new_url=canonical,
        new_source=source.strip(),
        actor=actor,
    )
    return reference


@transaction.atomic
def correct_profile_reference(
    *,
    reference_id: int,
    actor: User,
    platform: str,
    url: str,
    source: str,
    reason: str,
) -> LeadProfileReference:
    lead_id = (
        LeadProfileReference.objects.filter(pk=reference_id)
        .values_list("lead_id", flat=True)
        .first()
    )
    if lead_id is None:
        raise NotFound("Profile reference not found.")
    try:
        lead = Lead.objects.select_for_update().get(pk=lead_id)
        reference = LeadProfileReference.objects.select_for_update().get(pk=reference_id)
    except (Lead.DoesNotExist, LeadProfileReference.DoesNotExist) as exc:
        raise NotFound("Profile reference not found.") from exc
    assert_lead_access(lead, actor)
    canonical, normalized = canonical_profile_url(platform, url)
    if (
        LeadProfileReference.objects.filter(lead=lead, normalized_url=normalized)
        .exclude(pk=reference.pk)
        .exists()
    ):
        raise ProfileReferenceConflict()

    previous = {
        "platform": reference.platform,
        "url": reference.url,
        "source": reference.source,
    }
    reference.platform = platform
    reference.url = canonical
    reference.normalized_url = normalized
    reference.source = source.strip()
    try:
        with transaction.atomic():
            reference.save(
                update_fields=["platform", "url", "normalized_url", "source", "updated_at"]
            )
    except IntegrityError as exc:
        raise ProfileReferenceConflict() from exc
    LeadProfileReferenceEvent.objects.create(
        reference=reference,
        kind=LeadProfileReferenceEvent.Kind.CORRECTED,
        previous_platform=previous["platform"],
        new_platform=platform,
        previous_url=previous["url"],
        new_url=canonical,
        previous_source=previous["source"],
        new_source=source.strip(),
        reason=reason.strip(),
        actor=actor,
    )
    return reference
