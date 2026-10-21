"""Initial empty schema baseline for the core app; domain tables arrive in later slices."""

from django.db import migrations


class Migration(migrations.Migration):
    initial = True

    dependencies: list[tuple[str, str]] = []

    operations: list[migrations.Operation] = []
