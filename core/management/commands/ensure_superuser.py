"""
Create the first Super Admin from environment variables if no super admin exists yet.
Used on cloud hosts (Render) where there is no console to run `createsuperuser`.

    ADMIN_USERNAME=admin  ADMIN_PASSWORD=...  python manage.py ensure_superuser
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db.models import Q


class Command(BaseCommand):
    help = "Create a Super Admin from ADMIN_USERNAME / ADMIN_PASSWORD if none exists."

    def handle(self, *args, **opts):
        User = get_user_model()
        if User.objects.filter(Q(is_superuser=True) | Q(role="superadmin")).exists():
            self.stdout.write("Super Admin already exists.")
            return
        username = os.environ.get("ADMIN_USERNAME", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not username or not password:
            self.stdout.write("ADMIN_USERNAME / ADMIN_PASSWORD not set; no Super Admin created.")
            return
        User.objects.create_superuser(username=username, password=password, email="", role="superadmin")
        self.stdout.write(f"Super Admin '{username}' created.")
