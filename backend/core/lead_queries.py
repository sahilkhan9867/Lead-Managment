"""Validated search and filter helpers for permission-scoped lead querysets."""

from collections.abc import Mapping

from django.db.models import Q, QuerySet
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError

from core.models import Lead
from core.normalization import normalize_domain, normalize_email, normalize_name, normalize_phone

TEXT_FILTERS = {
    "industry": ("industry__icontains", 120),
    "source": ("source__icontains", 255),
    "city": ("city__icontains", 120),
    "country": ("country__icontains", 120),
}


def apply_lead_filters(queryset: QuerySet[Lead], params: Mapping[str, str]) -> QuerySet[Lead]:
    """Apply only the documented S08 filters to an already-scoped queryset."""
    search = params.get("search", "").strip()
    if len(search) > 100:
        raise ValidationError({"search": "Search text must be 100 characters or fewer."})
    if search:
        normalized_name = normalize_name(search)
        normalized_email = normalize_email(search)
        normalized_phone = normalize_phone(search)
        normalized_domain = normalize_domain(search)
        queryset = queryset.filter(
            Q(normalized_contact_name__icontains=normalized_name)
            | Q(normalized_email__icontains=normalized_email)
            | Q(normalized_phone__icontains=normalized_phone)
            | Q(company__normalized_name__icontains=normalized_name)
            | Q(company__domain__icontains=normalized_domain)
        )

    stage = params.get("stage", "").strip()
    valid_stages = {choice for choice, _label in Lead.Stage.choices}
    if stage and stage not in valid_stages:
        raise ValidationError({"stage": "Choose a valid lead stage."})
    if stage:
        queryset = queryset.filter(stage=stage)

    for key, (field, max_length) in TEXT_FILTERS.items():
        value = params.get(key, "").strip()
        if len(value) > max_length:
            raise ValidationError({key: f"Use {max_length} characters or fewer."})
        if value:
            queryset = queryset.filter(**{field: value})

    owner = params.get("owner", "").strip()
    if owner:
        if owner == "unassigned":
            queryset = queryset.filter(owner__isnull=True)
        else:
            try:
                owner_id = int(owner)
            except ValueError as exc:
                raise ValidationError({"owner": "Enter a valid user ID or 'unassigned'."}) from exc
            if owner_id < 1:
                raise ValidationError({"owner": "Enter a valid user ID or 'unassigned'."})
            queryset = queryset.filter(owner_id=owner_id)

    company = params.get("company", "").strip()
    if company:
        try:
            company_id = int(company)
        except ValueError as exc:
            raise ValidationError({"company": "Enter a valid company ID."}) from exc
        if company_id < 1:
            raise ValidationError({"company": "Enter a valid company ID."})
        queryset = queryset.filter(company_id=company_id)

    created_after_value = params.get("created_after", "").strip()
    created_before_value = params.get("created_before", "").strip()

    def safe_parse_date(value: str):
        try:
            return parse_date(value) if value else None
        except ValueError:
            return None

    created_after = safe_parse_date(created_after_value)
    created_before = safe_parse_date(created_before_value)
    if created_after_value and created_after is None:
        raise ValidationError({"created_after": "Enter a valid date in YYYY-MM-DD format."})
    if created_before_value and created_before is None:
        raise ValidationError({"created_before": "Enter a valid date in YYYY-MM-DD format."})
    if created_after and created_before and created_after > created_before:
        raise ValidationError({"created_before": "Use a date on or after the start date."})
    if created_after:
        queryset = queryset.filter(created_at__date__gte=created_after)
    if created_before:
        queryset = queryset.filter(created_at__date__lte=created_before)

    return queryset.distinct()
