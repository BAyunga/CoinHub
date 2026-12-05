"""Sign-in, sign-out and failed sign-in events."""
from datetime import timedelta

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver
from django.utils import timezone

from .models import AuditLog
from .utils import client_ip, record


@receiver(user_logged_in)
def log_sign_in(sender, request, user, **kwargs):
    record(request, action=AuditLog.Action.LOGIN, actor=user, obj=user,
           summary=f"{user.get_username()} signed in")


@receiver(user_logged_out)
def log_sign_out(sender, request, user, **kwargs):
    if user is not None:
        record(request, action=AuditLog.Action.LOGOUT, actor=user, obj=user,
               summary=f"{user.get_username()} signed out")


@receiver(user_login_failed)
def log_failed_sign_in(sender, credentials, request=None, **kwargs):
    username = str((credentials or {}).get("username", ""))[:150]
    ip = client_ip(request)
    # Bots can try thousands of times: keep one entry per address and username per minute.
    recent = AuditLog.objects.filter(
        action=AuditLog.Action.LOGIN_FAILED, actor_username=username, ip_address=ip,
        timestamp__gt=timezone.now() - timedelta(minutes=1),
    )
    if recent.exists():
        return
    record(request, action=AuditLog.Action.LOGIN_FAILED, actor=None, actor_username=username,
           target_type="auth.user", target_label="User", object_repr=username,
           summary=f"Failed sign-in attempt for '{username}'")
