"""
Automatic audit trail: every create / update / delete on a tracked model is
recorded with the user, IP, and the exact old -> new values.
"""
import threading

from django.db.models.signals import post_delete, post_save, pre_save

_local = threading.local()
SKIP_FIELDS = {"created_at", "updated_at", "created_by", "updated_by", "password", "last_login"}


def set_current(user, ip):
    _local.user, _local.ip = user, ip


def clear_current():
    _local.user, _local.ip = None, None


def get_current_user():
    return getattr(_local, "user", None)


def client_ip(request):
    """
    The visitor's IP. Behind a proxy (Render, Cloudflare Tunnel) set PROXY_COUNT to the number of
    proxies in front of the app: the address is then read from the right end of X-Forwarded-For,
    the part a visitor cannot fake. PROXY_COUNT=0 (office network) uses the direct connection.
    """
    from django.conf import settings

    count = getattr(settings, "PROXY_COUNT", 0)
    forwarded = [x.strip() for x in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if x.strip()]
    if count and forwarded:
        return forwarded[-min(count, len(forwarded))]
    return request.META.get("REMOTE_ADDR")


def _value(instance, field):
    if field.is_relation:
        related_id = getattr(instance, field.attname)
        if related_id is None:
            return None
        try:
            return str(getattr(instance, field.name))
        except Exception:
            return str(related_id)
    value = getattr(instance, field.attname)
    if value is None or value == "":
        return None
    if hasattr(field, "choices") and field.choices:
        display = dict(field.flatchoices).get(value)
        if display is not None:
            return str(display)
    return str(value)


def snapshot(instance):
    return {
        f.verbose_name.capitalize() if hasattr(f, "verbose_name") else f.name: _value(instance, f)
        for f in instance._meta.concrete_fields
        if f.name not in SKIP_FIELDS and not f.primary_key
    }


def log(action, instance=None, changes=None, description=""):
    from .models import AuditLog

    AuditLog.objects.create(
        user=get_current_user(),
        action=action,
        model_label=instance._meta.verbose_name.title() if instance is not None else "",
        object_id=str(instance.pk) if instance is not None and instance.pk else "",
        object_repr=str(instance)[:200] if instance is not None else "",
        changes=changes or {},
        description=description[:255],
        ip=getattr(_local, "ip", None),
    )


def _pre_save(sender, instance, **kwargs):
    instance._audit_old = None
    if instance.pk:
        old = sender._default_manager.filter(pk=instance.pk).first()
        if old is not None:
            instance._audit_old = snapshot(old)


def _post_save(sender, instance, created, **kwargs):
    new = snapshot(instance)
    old = getattr(instance, "_audit_old", None)
    if created or old is None:
        changes = {k: [None, v] for k, v in new.items() if v is not None}
        log("create", instance, changes)
    else:
        changes = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
        if changes:
            log("update", instance, changes)


def _post_delete(sender, instance, **kwargs):
    log("delete", instance, {k: [v, None] for k, v in snapshot(instance).items() if v is not None})


def track(*models):
    for model in models:
        uid = f"audit_{model._meta.label_lower}"
        pre_save.connect(_pre_save, sender=model, dispatch_uid=uid + "_pre")
        post_save.connect(_post_save, sender=model, dispatch_uid=uid + "_post")
        post_delete.connect(_post_delete, sender=model, dispatch_uid=uid + "_del")
