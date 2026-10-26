"""Shared JSON error shape and the default DRF exception adapter."""

from collections.abc import Mapping
from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def api_error(
    code: str,
    message: str,
    status_code: int,
    fields: Mapping[str, Any] | None = None,
) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": dict(fields or {})}},
        status=status_code,
    )


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(data, Mapping):
        detail = data.get("detail")
        fields = {key: value for key, value in data.items() if key != "detail"}
    else:
        detail = data
        fields = {}

    if detail is None:
        message = "The request contains invalid data."
        fields = dict(data) if isinstance(data, Mapping) else {"non_field_errors": data}
        code = "validation_error"
    else:
        message = str(detail)
        error_code = getattr(exc, "default_code", "request_error")
        code = str(error_code)
        if fields and "non_field_errors" not in fields:
            code = "validation_error"

    response.data = {
        "error": {
            "code": code,
            "message": message,
            "fields": dict(fields),
        }
    }
    return response
