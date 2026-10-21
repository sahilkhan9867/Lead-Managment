from core.views import health
from django.urls import path

urlpatterns = [
    path("api/health/", health, name="health"),
]

