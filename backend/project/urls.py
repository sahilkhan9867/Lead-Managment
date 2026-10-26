from core.auth_views import CsrfTokenView, LoginView, SessionView
from core.views import health
from django.urls import path

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/auth/csrf/", CsrfTokenView.as_view(), name="auth-csrf"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/session/", SessionView.as_view(), name="auth-session"),
]

