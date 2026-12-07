import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = 'Create the initial Render preview administrator if it does not exist.'

    def handle(self, *args, **options):
        username = os.environ.get('PREVIEW_ADMIN_USERNAME', '').strip()
        password = os.environ.get('PREVIEW_ADMIN_PASSWORD', '')
        email = os.environ.get('PREVIEW_ADMIN_EMAIL', '').strip()

        existing_user = User.objects.filter(username__iexact=username).first() if username else None
        if existing_user:
            if existing_user.is_superuser:
                self.stdout.write('Preview administrator already exists.')
                return
            raise CommandError('The configured preview username belongs to a non-admin account.')

        if not username and User.objects.filter(is_superuser=True).exists():
            self.stdout.write('An administrator already exists.')
            return

        if not username or not password:
            raise CommandError(
                'Set PREVIEW_ADMIN_USERNAME and PREVIEW_ADMIN_PASSWORD in the deployment environment.'
            )

        user = User(username=username, email=email)
        try:
            validate_password(password, user=user)
        except ValidationError as error:
            raise CommandError('; '.join(error.messages)) from error

        User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
        )
        self.stdout.write('Created the initial preview administrator.')
