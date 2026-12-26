from .models import AuditLog


def record(*, actor, action: str, object_type: str, object_id=None, changes: dict | None = None) -> AuditLog:
    """Append one audit entry for the current company. `actor` is a user, or None for the system."""
    return AuditLog.objects.create(
        actor_id=getattr(actor, "id", None),
        action=action,
        object_type=object_type,
        object_id=object_id,
        changes=changes or {},
    )
