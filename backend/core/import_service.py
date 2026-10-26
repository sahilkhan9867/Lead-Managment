"""Bounded, non-persistent parsing and validation for CSV/XLSX lead imports."""

import csv
import io
import json
from collections import defaultdict
from zipfile import BadZipFile

from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from core.models import Company, Lead
from core.normalization import normalize_domain, normalize_email, normalize_name, normalize_phone
from core.serializers import LeadSerializer

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DATA_ROWS = 5000
MAX_COLUMNS = 40
IMPORT_FIELDS = {
    "contact_name",
    "designation",
    "company_name",
    "company_domain",
    "business_email",
    "phone",
    "city",
    "country",
    "industry",
    "source",
    "logistics_needs",
    "trade_lanes",
}


class ImportFileError(ValueError):
    pass


def parse_upload(upload: UploadedFile) -> tuple[list[str], list[tuple[int, list[str]]]]:
    if upload.size > MAX_FILE_BYTES:
        raise ImportFileError("File exceeds the 5 MB upload limit.")
    filename = upload.name or ""
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content = upload.read()
    if b"\x00" in content and suffix == "csv":
        raise ImportFileError("CSV file contains invalid binary data.")
    try:
        if suffix == "csv":
            text = content.decode("utf-8-sig")
            records = list(csv.reader(io.StringIO(text, newline=""), strict=True))
        elif suffix == "xlsx":
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
            sheet = workbook.active
            records = []
            for row in sheet.iter_rows(values_only=False):
                values = []
                for cell in row:
                    if cell.data_type == "f":
                        raise ImportFileError(
                            "Formula cells are not accepted; upload plain values."
                        )
                    values.append("" if cell.value is None else str(cell.value))
                records.append(values)
                if len(records) > MAX_DATA_ROWS + 1:
                    raise ImportFileError("File exceeds the 5,000 data-row limit.")
            workbook.close()
        else:
            raise ImportFileError("Upload a .csv or .xlsx file.")
    except (
        UnicodeDecodeError,
        csv.Error,
        OSError,
        ValueError,
        BadZipFile,
        InvalidFileException,
        KeyError,
    ) as exc:
        if isinstance(exc, ImportFileError):
            raise
        raise ImportFileError("File could not be read. Check its format and contents.") from exc
    while records and not any(str(value).strip() for value in records[-1]):
        records.pop()
    if not records:
        raise ImportFileError("The file is empty.")
    headers = [str(value).strip() for value in records[0]]
    if not headers or not any(headers):
        raise ImportFileError("The first row must contain column headers.")
    if len(headers) > MAX_COLUMNS:
        raise ImportFileError("File exceeds the 40-column limit.")
    normalized_headers = [header.casefold() for header in headers]
    if any(not header for header in headers) or len(normalized_headers) != len(
        set(normalized_headers)
    ):
        raise ImportFileError("Column headers must be non-empty and unique.")
    rows = []
    for row_number, values in enumerate(records[1:], start=2):
        if not any(str(value).strip() for value in values if value is not None):
            continue
        if len(rows) >= MAX_DATA_ROWS:
            raise ImportFileError("File exceeds the 5,000 data-row limit.")
        if len(values) > len(headers):
            raise ImportFileError(f"Row {row_number} contains values without matching headers.")
        padded = [
            str(value).strip() if value is not None else "" for value in values[: len(headers)]
        ]
        padded.extend([""] * (len(headers) - len(padded)))
        rows.append((row_number, padded))
    return headers, rows


def validate_mapping(mapping_value: str, headers: list[str]) -> dict[str, str]:
    try:
        mapping = json.loads(mapping_value)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ImportFileError("Column mapping must be valid JSON.") from exc
    if not isinstance(mapping, dict) or any(key not in IMPORT_FIELDS for key in mapping):
        raise ImportFileError("Column mapping contains an unsupported lead field.")
    normalized = {header.casefold(): header for header in headers}
    result = {}
    used_headers = set()
    for field, header in mapping.items():
        if not isinstance(header, str) or header.casefold() not in normalized:
            raise ImportFileError(f"Mapped column for {field} was not found in the uploaded file.")
        actual = normalized[header.casefold()]
        if actual.casefold() in used_headers:
            raise ImportFileError("Each source column can be mapped only once.")
        used_headers.add(actual.casefold())
        result[field] = actual
    if "contact_name" not in result:
        raise ImportFileError("Map a column to Contact name.")
    return result


def _mapped_data(values: list[str], headers: list[str], mapping: dict[str, str]) -> dict[str, str]:
    indexes = {header: index for index, header in enumerate(headers)}
    return {field: values[indexes[header]] for field, header in mapping.items()}


def _company_for(data: dict[str, str], *, create: bool = False) -> Company | None:
    name = " ".join(data.get("company_name", "").split())
    domain = normalize_domain(data.get("company_domain", ""))
    if not name:
        return None
    matches = Company.objects.filter(normalized_name=normalize_name(name))
    if domain:
        matches = matches.filter(domain=domain)
    company = matches.order_by("id").first()
    if company or not create:
        return company
    return Company.objects.create(name=name, domain=domain)


def _duplicate_matches(data: dict[str, str], company: Company | None) -> list[tuple[int, str]]:
    email = normalize_email(data.get("business_email", ""))
    phone = normalize_phone(data.get("phone", ""))
    name = normalize_name(data.get("contact_name", ""))
    query = Q(pk__in=[])
    if email:
        query |= Q(normalized_email=email)
    if phone:
        query |= Q(normalized_phone=phone)
    if name and company and company.domain:
        query |= Q(normalized_contact_name=name, company__domain=company.domain)
    if not (email or phone or (name and company and company.domain)):
        return []
    leads = Lead.objects.filter(query).only(
        "id", "normalized_email", "normalized_phone", "normalized_contact_name", "company__domain"
    )
    results = []
    for lead in leads:
        reasons = []
        if email and lead.normalized_email == email:
            reasons.append("email")
        if phone and lead.normalized_phone == phone:
            reasons.append("phone")
        if (
            name
            and company
            and company.domain
            and lead.normalized_contact_name == name
            and lead.company
            and lead.company.domain == company.domain
        ):
            reasons.append("domain + contact name")
        if reasons:
            results.append((lead.pk, ", ".join(reasons)))
    return results


def inspect_rows(
    headers: list[str], rows: list[tuple[int, list[str]]], mapping: dict[str, str]
) -> list[dict[str, object]]:
    """Return per-row statuses without persisting uploaded source values."""
    outcomes = []
    seen: dict[str, dict[str, int]] = defaultdict(dict)
    for row_number, values in rows:
        data = _mapped_data(values, headers, mapping)
        company = _company_for(data)
        serializer_data = {
            key: value
            for key, value in data.items()
            if key
            in {
                "contact_name",
                "designation",
                "business_email",
                "phone",
                "city",
                "country",
                "industry",
                "source",
                "logistics_needs",
                "trade_lanes",
            }
        }
        if company:
            serializer_data["company"] = company.pk
        elif data.get("company_name") and not (data.get("business_email") or data.get("phone")):
            # A not-yet-created company still satisfies the approved minimum-intake rule.
            serializer_data["business_email"] = "import-preview@example.invalid"
        serializer = LeadSerializer(data=serializer_data)
        if not serializer.is_valid():
            detail = "; ".join(
                f"{key}: {', '.join(map(str, messages))}"
                for key, messages in serializer.errors.items()
            )
            outcomes.append({"row_number": row_number, "status": "rejected", "reason": detail})
            continue
        matches = _duplicate_matches(data, company)
        email = normalize_email(data.get("business_email", ""))
        phone = normalize_phone(data.get("phone", ""))
        repeated_rows = set()
        if email and email in seen["email"]:
            repeated_rows.add(seen["email"][email])
        if phone and phone in seen["phone"]:
            repeated_rows.add(seen["phone"][phone])
        domain = normalize_domain(data.get("company_domain", ""))
        domain_name_key = (
            f"{domain}|{normalize_name(data.get('contact_name', ''))}" if domain else ""
        )
        if domain_name_key and domain_name_key in seen["domain_name"]:
            repeated_rows.add(seen["domain_name"][domain_name_key])
        if matches or repeated_rows:
            reason = "; ".join(
                [f"matches existing lead #{lead_id} by {why}" for lead_id, why in matches]
            )
            if repeated_rows:
                reason = "; ".join(
                    filter(None, [reason, f"repeats an identifier from row {min(repeated_rows)}"])
                )
            outcomes.append(
                {
                    "row_number": row_number,
                    "status": "duplicate",
                    "reason": reason or "Duplicates an earlier import row.",
                }
            )
        else:
            outcomes.append(
                {"row_number": row_number, "status": "accepted", "reason": "Ready to import."}
            )
        if email:
            seen["email"].setdefault(email, row_number)
        if phone:
            seen["phone"].setdefault(phone, row_number)
        if domain_name_key:
            seen["domain_name"].setdefault(domain_name_key, row_number)
    return outcomes
