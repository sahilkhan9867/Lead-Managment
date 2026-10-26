"""Deterministic normalization helpers for stable lead search and review."""

import re
from urllib.parse import urlsplit

_WHITESPACE = re.compile(r"\s+")
_PHONE_SEPARATORS = re.compile(r"[\s()./-]+")


def normalize_name(value: str) -> str:
    """Trim, collapse whitespace, and casefold a person's or company's name."""
    return _WHITESPACE.sub(" ", value.strip()).casefold()


def normalize_email(value: str) -> str:
    """Normalize business email for lookup; format validation belongs to S07."""
    return value.strip().casefold()


def normalize_phone(value: str) -> str:
    """Remove common display separators without assuming a country calling code."""
    return _PHONE_SEPARATORS.sub("", value.strip())


def normalize_domain(value: str) -> str:
    """Extract a lowercase hostname from either a host or a URL-like value."""
    candidate = value.strip()
    if not candidate:
        return ""

    try:
        parsed = urlsplit(candidate if "://" in candidate else f"//{candidate}")
    except ValueError:
        return candidate.rstrip(".").casefold()
    hostname = parsed.hostname
    if hostname:
        return hostname.rstrip(".").casefold()
    return candidate.rstrip(".").casefold()
