from . import audit


class CurrentUserMiddleware:
    """Makes the logged-in user and IP available to the audit log signals."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
        audit.set_current(user, audit.client_ip(request))
        try:
            return self.get_response(request)
        finally:
            audit.clear_current()
