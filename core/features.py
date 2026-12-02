from functools import wraps

from django.shortcuts import render


def enabled_keys() -> set[str]:
    from .models import FeatureFlag

    return set(FeatureFlag.objects.filter(enabled=True).values_list("key", flat=True))


def request_features(request) -> set[str]:
    """Enabled feature keys, cached once per request."""
    if not hasattr(request, "_enabled_features"):
        request._enabled_features = enabled_keys()
    return request._enabled_features


def is_enabled(key: str, request=None) -> bool:
    if request is not None:
        return key in request_features(request)
    return key in enabled_keys()


def feature_required(*keys):
    """Block a view (friendly page) when any of the given features is switched off."""
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            enabled = request_features(request)
            missing = [k for k in keys if k not in enabled]
            if missing:
                from .registry import FEATURES

                names = [FEATURES[k].name if k in FEATURES else k for k in missing]
                return render(request, "core/feature_disabled.html",
                              {"feature_names": names, "page_title": "Feature band hai"}, status=403)
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


def sync_feature_flags(**kwargs):
    """post_migrate: create a FeatureFlag row for every registered feature."""
    from .models import FeatureFlag
    from .registry import FEATURES

    for f in FEATURES.values():
        obj, created = FeatureFlag.objects.get_or_create(
            key=f.key,
            defaults={"name": f.name, "group": f.group, "description": f.description,
                      "enabled": f.default and not f.planned, "order": f.order},
        )
        if not created:
            changed = False
            for attr in ("name", "group", "description", "order"):
                if getattr(obj, attr) != getattr(f, attr):
                    setattr(obj, attr, getattr(f, attr))
                    changed = True
            if f.planned and obj.enabled:
                obj.enabled = False
                changed = True
            if changed:
                obj.save()
