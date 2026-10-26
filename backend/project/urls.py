from core.auth_views import CsrfTokenView, LoginView, SessionView
from core.views import CompanyChoicesView, CompanyCreateView, LeadCreateView, LeadDetailView, health
from django.urls import path

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/companies/choices/", CompanyChoicesView.as_view(), name="company-choices"),
    path("api/companies/", CompanyCreateView.as_view(), name="company-create"),
    path("api/leads/", LeadCreateView.as_view(), name="lead-create"),
    path("api/leads/<int:pk>/", LeadDetailView.as_view(), name="lead-detail"),
    path("api/auth/csrf/", CsrfTokenView.as_view(), name="auth-csrf"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/session/", SessionView.as_view(), name="auth-session"),
]

