"""
Audit log: a permanent record of who did what in the admin panel, and when.

Entries are written by apps/audit/mixins.py (admin changes), apps/audit/signals.py (sign-ins)
and by explicit audit_action() calls (Ship Coins, bulk actions). They are read-only everywhere:
nobody can add, change or delete an entry through the admin, not even a superuser.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class AuditLog(models.Model):
    class Action(models.TextChoices):
        CREATE = "create", "Created"
        UPDATE = "update", "Changed"
        DELETE = "delete", "Deleted"
        ACTION = "action", "Action"             # e.g. Ship Coins, hide/show coins
        LOGIN = "login", "Signed in"
        LOGOUT = "logout", "Signed out"
        LOGIN_FAILED = "login_failed", "Failed sign-in"

    # When and who
    timestamp = models.DateTimeField(default=timezone.now, editable=False, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
        on_delete=models.SET_NULL, related_name="audit_entries",
        help_text="Empty for failed sign-ins and for system actions.",
    )
    actor_username = models.CharField(
        max_length=150, blank=True, editable=False,
        help_text="Copied at the time, so it stays readable if the account is renamed or deleted.",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True, editable=False)
    user_agent = models.CharField(max_length=255, blank=True, editable=False)
    path = models.CharField(max_length=255, blank=True, editable=False)

    # What happened
    action = models.CharField(max_length=20, choices=Action.choices, db_index=True, editable=False)
    target_type = models.CharField(max_length=100, blank=True, db_index=True, editable=False,
                                   help_text="app.model, e.g. catalog.cointype")
    target_label = models.CharField(max_length=100, blank=True, editable=False)
    object_id = models.CharField(max_length=64, blank=True, editable=False)
    object_repr = models.CharField(max_length=255, blank=True, editable=False)
    summary = models.CharField(max_length=500, blank=True, editable=False)
    changes = models.JSONField(
        default=dict, blank=True, editable=False,
        help_text='{"field": {"old": ..., "new": ...}}',
    )

    class Meta:
        verbose_name = "activity log entry"
        verbose_name_plural = "activity log"
        ordering = ["-timestamp", "-id"]
        default_permissions = ("view",)   # the only permission that exists: "Can view activity log entry"
        indexes = [
            models.Index(fields=["actor", "-timestamp"], name="audit_actor_time_idx"),
            models.Index(fields=["target_type", "object_id"], name="audit_target_idx"),
        ]

    def __str__(self):
        who = self.actor_username or "System"
        return f"{self.timestamp:%Y-%m-%d %H:%M} {who}: {self.summary or self.get_action_display()}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Audit log entries cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Audit log entries cannot be deleted.")
