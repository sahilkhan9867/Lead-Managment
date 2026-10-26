"""JSON endpoints for the same-origin, cookie-backed Django session flow."""

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import api_error
from core.models import User


def user_payload(user: User) -> dict[str, str]:
    return {
        "id": str(user.pk),
        "username": user.get_username(),
        "role": user.role,
        "display_name": user.get_full_name() or user.get_username(),
    }


class CsrfTokenView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = []
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            return api_error(
                "invalid_request",
                "Invalid username or password.",
                status.HTTP_400_BAD_REQUEST,
            )

        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active or user.role not in User.Role.values:
            return api_error(
                "authentication_failed",
                "Invalid username or password.",
                status.HTTP_401_UNAUTHORIZED,
            )

        login(request, user)
        return Response({"user": user_payload(user)})


class SessionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.is_active or user.role not in User.Role.values:
            return api_error(
                "permission_denied",
                "Access denied.",
                status.HTTP_403_FORBIDDEN,
            )
        return Response({"user": user_payload(user)})

    def delete(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)
