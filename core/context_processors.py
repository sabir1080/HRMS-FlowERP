from django.urls import NoReverseMatch, reverse

from .features import request_features
from .models import SiteSetting
from .permissions import can
from .registry import NAV_ITEMS, NAV_SECTIONS


def app_context(request):
    from .system import app_version

    ctx = {"site": SiteSetting.get(), "app_version": app_version()}
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return ctx

    enabled = request_features(request)
    path = request.path
    sections = {s: [] for s in NAV_SECTIONS}
    for item in NAV_ITEMS:
        if item.key != "core" and item.key not in enabled:
            continue
        if not can(user, item.action):
            continue
        try:
            url = reverse(item.url_name)
        except NoReverseMatch:
            continue
        prefix = item.match or url
        score = len(prefix) if (path == url or (prefix != "/" and path.startswith(prefix))) else 0
        sections.setdefault(item.section, []).append({"label": item.label, "url": url, "icon": item.icon,
                                                      "active": False, "_score": score})

    # Only the most specific matching menu item is highlighted.
    best = max((i for items in sections.values() for i in items), key=lambda i: i["_score"], default=None)
    if best and best["_score"]:
        best["active"] = True

    ctx.update({
        "nav_sections": [(name, items) for name, items in sections.items() if items],
        "features": enabled,
        "perm": {a: can(user, a) for a in ("view", "edit", "delete", "audit", "settings", "self", "approve")},
    })
    return ctx
