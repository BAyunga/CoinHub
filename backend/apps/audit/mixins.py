"""
Admin mixin that records every create, change and delete made through the admin panel.

Use it first in the class list:

    class CoinTypeAdmin(AuditedModelAdmin, admin.ModelAdmin): ...

Custom admin actions (bulk actions, buttons) call self.audit_action(...) themselves.
"""
from .models import AuditLog
from .utils import ALWAYS_EXCLUDED, describe, diff, record, snapshot


class AuditedModelAdmin:
    # extra field names to leave out of the log for this model (secrets are always left out)
    audit_exclude = ()

    # ---- remember the "before" values -------------------------------------------------
    def save_model(self, request, obj, form, change):
        if change and obj.pk:
            before = self.model._default_manager.filter(pk=obj.pk).first()
            if before is not None:
                if not hasattr(request, "_audit_before"):
                    request._audit_before = {}
                request._audit_before[obj.pk] = snapshot(before, self.audit_exclude)
        super().save_model(request, obj, form, change)

    # ---- create / change ----------------------------------------------------------------
    def log_addition(self, request, obj, message):
        entry = super().log_addition(request, obj, message)
        values = snapshot(obj, self.audit_exclude)
        changes = {k: {"old": None, "new": v} for k, v in values.items() if v not in (None, "", [])}
        record(request, action=AuditLog.Action.CREATE, obj=obj, changes=changes,
               summary=f"Created {self._audit_name(obj)}")
        return entry

    def log_change(self, request, obj, message):
        entry = super().log_change(request, obj, message)
        before = getattr(request, "_audit_before", {}).get(obj.pk)
        if before is None:
            # no field snapshot (e.g. the change-password page): use Django's own description
            text = entry.get_change_message() if entry is not None else ""
            record(request, action=AuditLog.Action.UPDATE, obj=obj,
                   summary=f"Changed {self._audit_name(obj)}: {text}".strip(": "))
            return entry
        changes = diff(before, snapshot(obj, self.audit_exclude))
        if changes:   # saving a form without changing anything is not an event
            record(request, action=AuditLog.Action.UPDATE, obj=obj, changes=changes,
                   summary=f"Changed {self._audit_name(obj)}: {describe(self.model, changes)}")
        return entry

    # ---- delete ---------------------------------------------------------------------------
    def delete_model(self, request, obj):
        self._audit_delete(request, obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in list(queryset):
            self._audit_delete(request, obj)
        super().delete_queryset(request, queryset)

    def _audit_delete(self, request, obj):
        values = snapshot(obj, self.audit_exclude)
        changes = {k: {"old": v, "new": None} for k, v in values.items() if v not in (None, "", [])}
        record(request, action=AuditLog.Action.DELETE, obj=obj, changes=changes,
               summary=f"Deleted {self._audit_name(obj)}")

    # ---- custom actions -------------------------------------------------------------------
    def audit_action(self, request, obj, summary, changes=None):
        """Record a custom admin action (Ship Coins, hide/show coins, bulk actions ...)."""
        record(request, action=AuditLog.Action.ACTION, obj=obj, summary=summary, changes=changes or {})

    def _audit_name(self, obj):
        return f"{self.model._meta.verbose_name} '{obj}'"
