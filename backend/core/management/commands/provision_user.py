"""Create an application user without exposing signup or password arguments."""

from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from core.models import User


class Command(BaseCommand):
    help = "Provision an application user with an explicit application role."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=User.Role.values, required=True)

    def handle(self, *args, **options):
        username = options["username"].strip()
        if not username:
            raise CommandError("Username cannot be blank.")
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError("A user with that username already exists.")

        password = getpass("Password: ")
        confirmation = getpass("Confirm password: ")
        if not password or password != confirmation:
            raise CommandError("Passwords must be non-empty and match.")

        user = User.objects.create_user(
            username=username,
            password=password,
            role=options["role"],
        )
        self.stdout.write(self.style.SUCCESS(f"Provisioned {user.username} ({user.role})."))
