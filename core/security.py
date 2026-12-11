"""Keeps the system inside the office network and protects logins.

* LanOnlyMiddleware   - answers only computers whose address is in ALLOWED_NETWORKS, plus the
                        "Doosre Computers" list when remote access is switched on.
* IdleLogoutMiddleware - logs a user out after IDLE_LOGOUT_MINUTES without any activity.
* login lock helpers   - LOGIN_MAX_ATTEMPTS wrong passwords lock that username for a while.
"""
import ipaddress
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.core.cache import cache
from django.http import HttpResponseBadRequest, HttpResponseForbidden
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


def _addr(ip):
    try:
        addr = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return None
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr


def ip_allowed(ip):
    addr = _addr(ip)
    if addr is None:
        return False
    return any(addr in net for net in _networks() if net.version == addr.version)


# ------------------------------------------------------------------ "Doosre Computers" (remote access)
REMOTE_CACHE_KEY = "remote_access_networks"


def remote_networks():
    """Networks of the active AllowedComputer rows, or [] when remote access is switched off."""
    nets = cache.get(REMOTE_CACHE_KEY)
    if nets is None:
        nets = []
        try:
            from .models import AllowedComputer, SiteSetting

            if SiteSetting.get().remote_access:
                for ip in AllowedComputer.objects.filter(is_active=True).values_list("ip", flat=True):
                    try:
                        nets.append(ipaddress.ip_network(ip, strict=False))
                    except ValueError:
                        continue
        except Exception:   # database not ready yet (first start): nobody else gets in
            nets = []
        cache.set(REMOTE_CACHE_KEY, nets, 60)
    return nets


def clear_remote_cache(*args, **kwargs):
    cache.delete(REMOTE_CACHE_KEY)


def remote_ip_allowed(ip):
    addr = _addr(ip)
    if addr is None:
        return False
    return any(addr in net for net in remote_networks() if net.version == addr.version)


def local_host_ok(raw_host):
    """Standalone: the Host header must be localhost, this computer's name, or a private/loopback IP."""
    import socket

    host = (raw_host or "").strip().lower()
    if host.startswith("["):                      # [::1]:8000
        host = host[1:host.find("]")] if "]" in host else host
    elif host.count(":") == 1:                    # 192.168.1.20:8000
        host = host.split(":")[0]
    host = host.rstrip(".")
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        if host == socket.gethostname().lower():
            return True
    except OSError:
        pass
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False                              # some other name: maybe a DNS-rebinding page
    return addr.is_loopback or addr.is_private


class LanOnlyMiddleware:
    """Refuse every request that does not come from the office network.

    Uses the real connection address (REMOTE_ADDR) only. X-Forwarded-For is ignored on purpose,
    because anyone can type it.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ip = request.META.get("REMOTE_ADDR")
        if settings.LAN_ONLY and not ip_allowed(ip) and not remote_ip_allowed(ip):
            return HttpResponseForbidden(_DENIED_PAGE)
        if getattr(settings, "LOCAL_HOST_CHECK", False) and not local_host_ok(request.META.get("HTTP_HOST")):
            return HttpResponseBadRequest("Bad Request")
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
