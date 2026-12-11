"""Find out whether a record is still referred to by other records.

Used before deleting setup data (ranks, shifts, branches, patterns...): a record that is already in
use is switched off (Inactive) instead of deleted, so old records keep their meaning and it can be
switched back on later.
"""
from django.db.models import ProtectedError


def usage(obj) -> list[str]:
    """Names of the kinds of records that point at obj, e.g. ['employee', 'roster entry']."""
    found = []
    for rel in obj._meta.related_objects:
        if not (rel.one_to_many or rel.one_to_one or rel.many_to_many):
            continue
        model = rel.related_model
        qs = model._default_manager.filter(**{rel.field.name: obj})
        if qs.exists():
            name = str(model._meta.verbose_name)
            if name not in found:
                found.append(name)
    return found


def delete_or_deactivate(obj):
    """Delete obj, or switch it off if other records use it.

    Returns ("deleted", []) or ("deactivated", [kinds of records using it]).
    """
    used = usage(obj)
    if not used:
        try:
            obj.delete()
            return "deleted", []
        except ProtectedError as e:
            used = sorted({str(o._meta.verbose_name) for o in e.protected_objects})
    obj.is_active = False
    obj.save(update_fields=["is_active"])
    return "deactivated", used


def deactivated_message(obj, used) -> str:
    return (f"'{obj}' istemal mein hai ({', '.join(used)}), is liye delete ki jagah Inactive kar diya. "
            "Purana record waisa hi rahega. Edit se wapas Active kar sakte hain.")
