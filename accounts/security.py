"""
Login protection:
  * lock a username after too many wrong passwords (and a high per-IP limit)
  * stronger passwords (letters + digits)
  * optional: Super Admin / Admin only from listed office IPs (ADMIN_ALLOWED_IPS)
"""
import ipaddress
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.utils import timezone

from core.audit import client_ip


# ------------------------------------------------------------------ lockout
def _window():
    return timezone.now() - timedelta(minutes=settings.LOGIN_LOCK_MINUTES)


def lock_message(username, ip):
    """Text to show when this login must be refused, else None."""
    from .models import LoginAttempt

    recent = LoginAttempt.objects.filter(at__gte=_window())
    if username and recent.filter(username__iexact=username).count() >= settings.LOGIN_MAX_ATTEMPTS:
        return (f"Bohat dafa ghalat password. Yeh account {settings.LOGIN_LOCK_MINUTES} minute ke liye band hai. "
                "Baad mein koshish karein ya Super Admin se rabta karein.")
    if ip and recent.filter(ip=ip).count() >= settings.LOGIN_MAX_ATTEMPTS_PER_IP:
        return f"Is jagah se bohat ghalat koshishen hui hain. {settings.LOGIN_LOCK_MINUTES} minute baad koshish karein."
    return None


def record_failure(username, ip):
    from .models import LoginAttempt

    LoginAttempt.objects.create(username=(username or "")[:150], ip=ip)
    # keep the table small
    LoginAttempt.objects.filter(at__lt=timezone.now() - timedelta(days=7)).delete()


def clear_failures(username):
    from .models import LoginAttempt

    LoginAttempt.objects.filter(username__iexact=username).delete()


# ------------------------------------------------------------------ admin IP restriction
def _networks():
    nets = []
    for item in settings.ADMIN_ALLOWED_IPS:
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            pass
    return nets


def ip_allowed_for(user, ip) -> bool:
    nets = _networks()
    if not nets or not (user.is_superuser or user.role in ("superadmin", "admin")):
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except (TypeError, ValueError):
        return False
    return any(addr in n for n in nets)


ADMIN_IP_MESSAGE = "Admin account sirf daftar ke network se khul sakta hai."


class AdminIPMiddleware:
    """Signs out an Admin / Super Admin session that is used from a non-allowed IP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if settings.ADMIN_ALLOWED_IPS and user is not None and user.is_authenticated \
                and not ip_allowed_for(user, client_ip(request)):
            logout(request)
            from django.contrib import messages

            messages.error(request, ADMIN_IP_MESSAGE)
            return redirect("login")
        return self.get_response(request)


# ------------------------------------------------------------------ password rule
class LetterAndDigitValidator:
    def validate(self, password, user=None):
        if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
            raise ValidationError("Password mein huroof (a-z) aur number (0-9) dono hone chahiye.",
                                  code="password_letters_digits")

    def get_help_text(self):
        return "Password mein huroof aur number dono hon."
