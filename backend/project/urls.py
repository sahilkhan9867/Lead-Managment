from core.auth_views import CsrfTokenView, LoginView, SessionView
from core.views import (
    CompanyChoicesView,
    CompanyCreateView,
    LeadDetailView,
    LeadListCreateView,
    DuplicateReviewView,
    health,
)
from django.urls import path

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/companies/choices/", CompanyChoicesView.as_view(), name="company-choices"),
    path("api/companies/", CompanyCreateView.as_view(), name="company-create"),
    path("api/leads/", LeadListCreateView.as_view(), name="lead-list-create"),
    path("api/leads/<int:pk>/", LeadDetailView.as_view(), name="lead-detail"),
    path("api/duplicates/", DuplicateReviewView.as_view(), name="duplicate-review"),
    path("api/auth/csrf/", CsrfTokenView.as_view(), name="auth-csrf"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/session/", SessionView.as_view(), name="auth-session"),
]

