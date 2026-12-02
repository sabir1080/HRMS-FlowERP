from datetime import date

from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def cell(value):
    """Render a report cell: plain value, {"text","url"} link, or {"text","badge"} badge."""
    if isinstance(value, dict):
        if "badge" in value:
            return format_html('<span class="badge badge-{}">{}</span>', value["badge"], value["text"])
        if "url" in value:
            return format_html('<a class="row-link" href="{}">{}</a>', value["url"], value["text"])
        return value.get("text", "")
    if isinstance(value, bool):
        return format_html('<span class="badge badge-{}">{}</span>', "good" if value else "neutral",
                           "Yes" if value else "No")
    if isinstance(value, date):
        return value.strftime("%d-%m-%Y")
    if value is None:
        return ""
    return value


@register.filter
def get_item(d, key):
    try:
        return d[key]
    except (KeyError, IndexError, TypeError):
        return None


@register.filter
def in_set(value, collection):
    return value in collection


@register.simple_tag
def status_tone(status):
    return {"active": "good", "suspended": "warning", "dismissed": "critical"}.get(status, "neutral")


@register.filter
def initials(name):
    parts = (name or "").split()
    return "".join(p[0] for p in parts[:2]).upper() or "?"
