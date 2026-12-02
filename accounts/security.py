"""Login protection: lock a username after too many wrong passwords (and a high per-IP limit)."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone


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
