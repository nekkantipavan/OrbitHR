import uuid

from django.db import transaction

from .tenancy import set_current_tenant

TENANT_SESSION_KEY = "tenant_id"


class TenantMiddleware:
    """Scope each request's transaction to the tenant stored in the session.

    It must run before AuthenticationMiddleware: loading the logged-in user reads the
    row-level-secured users table, which returns nothing until the tenant is set.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with transaction.atomic():
            set_current_tenant(self._tenant_from_session(request))
            return self.get_response(request)

    @staticmethod
    def _tenant_from_session(request):
        raw = request.session.get(TENANT_SESSION_KEY)
        if not raw:
            return None
        try:
            return uuid.UUID(str(raw))
        except ValueError:
            return None
