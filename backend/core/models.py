"""Application identity and role mapping."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MANAGER = "manager", "Manager"
        CALLER = "caller", "Caller"
        RESEARCHER = "researcher", "Researcher"

    # Blank is intentional: provisioned users without an explicit role are denied.
    role = models.CharField(max_length=16, choices=Role.choices, blank=True, default="")

    def save(self, *args, **kwargs):
        if self.is_superuser and not self.role:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)
