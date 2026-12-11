"""Keeps the system inside the office network and protects logins.

* LanOnlyMiddleware   - answers only computers whose address is in ALLOWED_NETWORKS.
* IdleLogoutMiddleware - logs a user out after IDLE_LOGOUT_MINUTES without any activity.
* login lock helpers   - LOGIN_MAX_ATTEMPTS wrong passwords lock that username for a while.
"""
import ipaddress
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.shortcuts import redirect

_DENIED_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Access denied</title>
<style>body{font:16px/1.6 "Segoe UI",Arial,sans-serif;background:#0b1f44;color:#fff;display:grid;place-items:center;
min-height:100vh;margin:0}div{max-width:460px;padding:32px;text-align:center}h1{font-size:26px;margin:0 0 8px}
p{color:#c7d2e5}</style></head><body><div><h1>Access denied</h1>
<p>Yeh system sirf daftar ke network par chalta hai.<br>This system is available on the office network only.</p>
</div></body></html>"""


def _networks():
    nets = []
    for item in settings.ALLOWED_NETWORKS:
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    return nets


def ip_allowed(ip):
    try:
        addr = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return any(addr in net for net in _networks() if net.version == addr.version)


class LanOnlyMiddleware:
    """Refuse every request that does not come from the office network.

    Uses the real connection address (REMOTE_ADDR) only. X-Forwarded-For is ignored on purpose,
    because anyone can type it.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.LAN_ONLY and not ip_allowed(request.META.get("REMOTE_ADDR")):
            return HttpResponseForbidden(_DENIED_PAGE)
        return self.get_response(request)


class IdleLogoutMiddleware:
    """Log out a screen that was left alone, so nobody else can use an open session."""

    KEY = "_last_seen"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limit = settings.IDLE_LOGOUT_MINUTES * 60
        user = getattr(request, "user", None)
        if limit and user is not None and user.is_authenticated:
            now = int(time.time())
            last = request.session.get(self.KEY)
            if last and now - last > limit:
                logout(request)
                messages.info(request, f"{settings.IDLE_LOGOUT_MINUTES} minute koi kaam nahi hua, is liye aap "
                                       "logout ho gaye. Dobara login karein.")
                return redirect(settings.LOGIN_URL)
            request.session[self.KEY] = now
        return self.get_response(request)


# ------------------------------------------------------------------ login lock
def _key(username):
    return "login-fail:" + (username or "").strip().lower()


def is_locked(username):
    return cache.get(_key(username), 0) >= settings.LOGIN_MAX_ATTEMPTS


def record_failure(username):
    key = _key(username)
    count = cache.get(key, 0) + 1
    cache.set(key, count, settings.LOGIN_LOCK_MINUTES * 60)
    return count


def clear_failures(username):
    cache.delete(_key(username))
