"""
Role based permissions.

  action     superadmin  admin  clerk  viewer  employee
  view           ✓         ✓      ✓      ✓
  edit           ✓         ✓      ✓
  delete         ✓         ✓
  audit          ✓         ✓
  settings       ✓
  self       anyone whose login is linked to an employee record (own leave / roster / attendance)

Modules can add their own actions through register_check(), e.g. the Leave
module adds "approve" for users named in the approval chain.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ACTION_ROLES = {
    "view": {"admin", "clerk", "viewer"},
    "edit": {"admin", "clerk"},
    "delete": {"admin"},
    "audit": {"admin"},
    "settings": set(),
}

EXTRA_CHECKS = {}   # action -> func(user) -> bool


def register_check(action, func):
    EXTRA_CHECKS[action] = func


def can(user, action: str) -> bool:
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    if action == "self":
        return getattr(user, "employee_id", None) is not None
    if user.is_super_admin:
        return True
    if user.role in ACTION_ROLES.get(action, set()):
        return True
    check = EXTRA_CHECKS.get(action)
    return bool(check and check(user))


def action_required(action: str):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not can(request.user, action):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return login_required(wrapped)
    return decorator
