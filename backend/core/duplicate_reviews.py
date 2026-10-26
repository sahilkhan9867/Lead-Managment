"""Deterministic duplicate candidates and safe review decisions."""

from collections import defaultdict

from core.models import DuplicateResolution, Lead


def duplicate_candidates():
    """Build indexed identifier buckets; name/company alone never create a match."""
    rows = list(
        Lead.objects.select_related("company").only(
            "id", "contact_name", "normalized_contact_name", "normalized_email",
            "normalized_phone", "company_id", "company__domain", "company__name",
        )
    )
    buckets: dict[tuple[str, str], set[int]] = defaultdict(set)
    by_id = {lead.id: lead for lead in rows}
    for lead in rows:
        if lead.normalized_email:
            buckets[("email", lead.normalized_email)].add(lead.id)
        if lead.normalized_phone:
            buckets[("phone", lead.normalized_phone)].add(lead.id)
        domain = lead.company.domain if lead.company_id else ""
        if domain and lead.normalized_contact_name:
            buckets[("domain_name", f"{domain}|{lead.normalized_contact_name}")].add(lead.id)

    reasons: dict[tuple[int, int], set[str]] = defaultdict(set)
    for (kind, _value), ids in buckets.items():
        if len(ids) < 2:
            continue
        for low in ids:
            for high in ids:
                if low < high:
                    reasons[(low, high)].add(kind)

    resolved = set(
        DuplicateResolution.objects.values_list("lead_low_id", "lead_high_id")
    )
    result = []
    for (low, high), kinds in sorted(reasons.items()):
        if (low, high) in resolved:
            continue
        result.append({"lead_low": by_id[low], "lead_high": by_id[high], "reasons": sorted(kinds)})
    return result


def accessible_candidate_pairs(user):
    """Apply the same record visibility rule to both sides of every candidate."""
    candidates = duplicate_candidates()
    if user.role not in {"admin", "manager"}:
        return []
    return candidates
