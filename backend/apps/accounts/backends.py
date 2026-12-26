from django.contrib.auth.backends import BaseBackend

from .models import User


class TenantBackend(BaseBackend):
    """Password login inside the tenant the request is already scoped to.

    Row-level security limits `User.objects` to the current tenant, so a plain username
    lookup is enough. With no tenant set it finds nobody, so it fails closed.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        user = User.objects.filter(username=username).first()
        if user is None:
            User().set_password(password)  # equalise timing so unknown names are not revealed
            return None
        if user.check_password(password) and user.is_active:
            return user
        return None

    def get_user(self, user_id):
        user = User.objects.filter(pk=user_id).first()
        return user if user and user.is_active else None
