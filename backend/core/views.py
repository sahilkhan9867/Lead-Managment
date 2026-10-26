from django.http import HttpRequest, JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(_request):
    """Liveness endpoint; intentionally returns no configuration or secret data."""
    return Response({"status": "ok"})


def csrf_failure_view(_request: HttpRequest, reason: str = "") -> JsonResponse:
    del reason
    return JsonResponse(
        {
            "error": {
                "code": "csrf_failed",
                "message": "Your security token expired. Refresh and try again.",
                "fields": {},
            }
        },
        status=403,
    )

