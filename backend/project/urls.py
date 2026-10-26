from core.auth_views import CsrfTokenView, LoginView, SessionView
from core.views import (
    AssigneeListView,
    CompanyChoicesView,
    CompanyCreateView,
    DuplicateReviewView,
    ImportBatchDetailView,
    ImportBatchListView,
    ImportCommitView,
    ImportPreviewView,
    LeadAssignmentHistoryView,
    LeadAssignmentView,
    LeadDetailView,
    LeadListCreateView,
    LeadStageHistoryView,
    LeadStageTransitionView,
    health,
)
from django.urls import path

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/companies/choices/", CompanyChoicesView.as_view(), name="company-choices"),
    path("api/companies/", CompanyCreateView.as_view(), name="company-create"),
    path("api/leads/", LeadListCreateView.as_view(), name="lead-list-create"),
    path("api/leads/<int:pk>/", LeadDetailView.as_view(), name="lead-detail"),
    path("api/leads/<int:pk>/assignment/", LeadAssignmentView.as_view(), name="lead-assignment"),
    path(
        "api/leads/<int:pk>/assignment-history/",
        LeadAssignmentHistoryView.as_view(),
        name="lead-assignment-history",
    ),
    path(
        "api/leads/<int:pk>/stage-history/",
        LeadStageHistoryView.as_view(),
        name="lead-stage-history",
    ),
    path(
        "api/leads/<int:pk>/stage-transition/",
        LeadStageTransitionView.as_view(),
        name="lead-stage-transition",
    ),
    path("api/assignees/", AssigneeListView.as_view(), name="assignee-list"),
    path("api/duplicates/", DuplicateReviewView.as_view(), name="duplicate-review"),
    path("api/imports/preview/", ImportPreviewView.as_view(), name="import-preview"),
    path("api/imports/commit/", ImportCommitView.as_view(), name="import-commit"),
    path("api/imports/", ImportBatchListView.as_view(), name="import-list"),
    path("api/imports/<int:pk>/", ImportBatchDetailView.as_view(), name="import-detail"),
    path("api/auth/csrf/", CsrfTokenView.as_view(), name="auth-csrf"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/session/", SessionView.as_view(), name="auth-session"),
]
