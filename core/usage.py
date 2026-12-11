"""Check whether a record is linked to other records before it is deleted.

The rule everywhere in HRMS: a record that other records point at is never deleted. The user
gets a message naming what it is linked to, and can switch it off (Inactive) instead.
"""
from django.db import models


def _label(model, n: int) -> str:
    meta = model._meta
    if n == 1:
        return f"1 {meta.verbose_name}"
    plural = str(meta.verbose_name_plural)
    if plural.endswith("ys") and plural[-3:-2] not in "aeiou":   # Django's default "entrys" -> "entries"
        plural = plural[:-2] + "ies"
    return f"{n} {plural}"


def linked_records(obj, ignore=()) -> list[str]:
    """['12 employees', '340 roster entries', ...]: the records that point at obj.

    ignore: related models that belong to obj itself and go with it (e.g. an employee's postings).
    """
    out = []
    for rel in obj._meta.get_fields(include_hidden=True):
        if not (rel.auto_created and not rel.concrete and rel.is_relation):
            continue
        model = rel.related_model
        if model is None or model._meta.auto_created or model in ignore:
            continue   # auto through-tables of many-to-many fields are counted through the field itself
        n = model._default_manager.filter(**{rel.field.name: obj}).count()
        if n:
            out.append(_label(model, n))
    return out


def blocked_message(obj, links, hint=None) -> str:
    hint = hint or "Agar ab istemal nahi karna to Edit karke 'Active' ka tick hata dein (Inactive)."
    return f"'{obj}' delete nahi ho sakta, kyun ke yeh in records ke saath munsalik hai: {', '.join(links)}. {hint}"


def try_delete(obj, ignore=(), hint=None):
    """Delete obj only if nothing is linked to it. Returns (deleted: bool, message: str)."""
    links = linked_records(obj, ignore)
    if links:
        return False, blocked_message(obj, links, hint)
    name = str(obj)
    try:
        obj.delete()
    except models.ProtectedError as e:
        found = {}
        for o in e.protected_objects:
            found[type(o)] = found.get(type(o), 0) + 1
        return False, blocked_message(obj, [_label(m, n) for m, n in found.items()], hint)
    return True, f"'{name}' delete ho gaya."
