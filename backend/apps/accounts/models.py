from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from common.fields import EncryptedCharField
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
    totp_secret = EncryptedCharField(max_length=64, blank=True)
    totp_enabled = models.BooleanField(default=False)
    totp_last_counter = models.BigIntegerField(default=0, help_text="Newest code step accepted, so a code works once.")
    totp_recovery = models.JSONField(default=list, blank=True, help_text="Hashes of unused recovery codes.")
    totp_failures = models.PositiveSmallIntegerField(default=0)
    totp_locked_until = models.DateTimeField(null=True, blank=True)
    updates_seen_at = models.DateTimeField(null=True, blank=True, help_text="When this login last opened My updates.")

    USERNAME_FIELD = "username"
    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "username"], name="uniq_user_per_tenant")]

    def __str__(self):
        return self.username


class Role(TenantModel):
    """A named set of permissions. System roles are created for every company."""

    code = models.SlugField(max_length=40)
    name = models.CharField(max_length=80)
    is_system = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_role_code_per_tenant")]

    def __str__(self):
        return self.code


class RolePermission(TenantModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="grants")
    permission = models.CharField(max_length=60, help_text="A key of accounts.catalog.PERMISSIONS")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_permission_per_role")]


class UserRole(TenantModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_links")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_links")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="uniq_role_per_user")]


class UserDepartment(TenantModel):
    """Limits a login to some departments (and the sections and lines under them). No rows means every
    department. Like `UserPlant`, the unit is a plain id so `accounts` does not depend on `org`."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="department_links")
    org_unit_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "org_unit_id"], name="uniq_department_per_user")]


class UserPlant(TenantModel):
    """Limits a login to some plants. No rows means every plant. The plant is a plain id so `accounts`
    does not depend on `org`; `org` checks it when it is set."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="plant_links")
    plant_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "plant_id"], name="uniq_plant_per_user")]
