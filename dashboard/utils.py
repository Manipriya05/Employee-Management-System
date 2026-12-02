from .models import ActivityLog


def log_activity(user, action, obj=None):
    ActivityLog.objects.create(
        actor=user,
        action=action,
        object_type=obj.__class__.__name__ if obj else '',
        object_id=str(obj.pk) if obj else '',
    )