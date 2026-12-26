from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from common.models import TenantModel


class UserManager(BaseUserManager):
    def create_user(self, tenant, username, password, **extra):
        if not password:
            raise ValueError("A password is required.")
        user = self.model(tenant=tenant, username=username, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(TenantModel, AbstractBaseUser):
    """A login belonging to one tenant. The same username can exist in two companies."""

    username = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    # Link to the employee record, kept as a plain id so `accounts` does not depend on `people`.
    person_id = models.UUIDField(null=True, blank=True)

    USERNAME_FIELD = "username"
    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "username"], name="uniq_user_per_tenant")]

    def __str__(self):
        return self.username
