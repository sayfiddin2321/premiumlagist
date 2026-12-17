import getpass

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from accounts.models import User


class Command(BaseCommand):
    help = "Birinchi Super Admin akkauntini yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--first-name", default="Admin")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--password", help="Ko'rsatilmasa, so'raladi.")

    def handle(self, *a, **o):
        if User.objects.filter(username=o["username"]).exists():
            raise CommandError("Bu login band.")
        pw = o["password"] or getpass.getpass("Parol: ")
        try:
            validate_password(pw)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        User.objects.create_superuser(username=o["username"], password=pw, first_name=o["first_name"],
                                      last_name=o["last_name"], role="admin")
        self.stdout.write(self.style.SUCCESS("Super Admin yaratildi."))
