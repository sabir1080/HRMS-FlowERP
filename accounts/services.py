"""Keep an employee's login in step with their posting at Police-15, Calling Center."""
from django.db.models import Q


def sync_login_with_posting(employee):
    """Switch the linked login off when the employee is no longer posted, and back on at a new posting.

    Only a login this rule switched off is switched back on; one an admin disabled by hand stays off.
    Returns a message for the user, or "" when nothing changed.
    """
    from .models import User

    user = User.objects.filter(employee=employee).first()
    if user is None:
        return ""
    posted = employee.stints.filter(transfer_date__isnull=True).exists()
    if not posted and user.is_active:
        if user.is_super_admin and not User.objects.filter(
                Q(is_superuser=True) | Q(role=User.Role.SUPERADMIN), is_active=True).exclude(pk=user.pk).exists():
            return (f"'{user.username}' akela Super Admin hai, is liye us ka login band nahi kiya gaya. "
                    "Pehle koi doosra Super Admin banayein.")
        user.is_active = False
        user.disabled_by_transfer = True
        user.save(update_fields=["is_active", "disabled_by_transfer"])
        return f"'{user.username}' ka HRMS login band kar diya gaya (ab Police-15, Calling Center par posted nahi)."
    if posted and not user.is_active and user.disabled_by_transfer:
        user.is_active = True                        # save() clears disabled_by_transfer
        user.save(update_fields=["is_active"])
        return f"'{user.username}' ka HRMS login dobara chalu ho gaya."
    return ""
