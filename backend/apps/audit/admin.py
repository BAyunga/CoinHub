"""
The "Activity log" page (sidebar: Audit > Activity log).

Who can see it: only users who hold the permission "audit | activity log entry | Can view
activity log entry" (give it to a user or a group), and superusers. Nobody can add, change or
delete entries.

This module also re-registers the Users and Groups admin pages so that changes to staff
accounts and permissions are recorded too.
"""
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group, User
from django.utils.html import format_html, format_html_join

from .mixins import AuditedModelAdmin
from .models import AuditLog

BADGE_COLOURS = {
    AuditLog.Action.CREATE: "#27ae60",
    AuditLog.Action.UPDATE: "#2980b9",
    AuditLog.Action.DELETE: "#c0392b",
    AuditLog.Action.ACTION: "#8e44ad",
    AuditLog.Action.LOGIN: "#16a085",
    AuditLog.Action.LOGOUT: "#7f8c8d",
    AuditLog.Action.LOGIN_FAILED: "#e67e22",
}


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "who", "action_badge", "target", "summary", "ip_address")
    list_display_links = ("timestamp", "summary")
    list_filter = ("action", "target_type", "timestamp", "actor")
    search_fields = ("actor_username", "object_repr", "summary", "ip_address")
    date_hierarchy = "timestamp"
    list_per_page = 50
    list_select_related = ("actor",)
    actions = None
    ordering = ("-timestamp", "-id")

    fieldsets = (
        ("When and who", {"fields": ("timestamp", "actor_username", "actor", "ip_address", "user_agent", "path")}),
        ("What happened", {"fields": ("action", "summary", "target_label", "object_repr", "object_id")}),
        ("Details (before and after)", {"fields": ("changes_table",)}),
    )
    readonly_fields = (
        "timestamp", "actor_username", "actor", "ip_address", "user_agent", "path",
        "action", "summary", "target_label", "object_repr", "object_id", "changes_table",
    )

    # ---- who may see it -------------------------------------------------------------
    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.has_perm("audit.view_auditlog")

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    # nobody, not even a superuser, can add, edit or delete entries
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    # ---- columns --------------------------------------------------------------------
    @admin.display(description="Who", ordering="actor_username")
    def who(self, obj):
        return obj.actor_username or "System"

    @admin.display(description="Action", ordering="action")
    def action_badge(self, obj):
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:3px;font-size:11px;'
            'white-space:nowrap">{}</span>',
            BADGE_COLOURS.get(obj.action, "#95a5a6"), obj.get_action_display(),
        )

    @admin.display(description="What", ordering="object_repr")
    def target(self, obj):
        if not obj.target_label:
            return "-"
        return f"{obj.target_label}: {obj.object_repr}" if obj.object_repr else obj.target_label

    @admin.display(description="Changes")
    def changes_table(self, obj):
        if not obj.changes:
            return "No field values were recorded for this entry."

        def show(value):
            if isinstance(value, list):
                value = ", ".join(value) if value else "none"
            return "(empty)" if value in (None, "") else value

        rows = format_html_join(
            "", "<tr><td><b>{}</b></td><td>{}</td><td>{}</td></tr>",
            ((name.replace("_", " ").capitalize(), show(v.get("old")), show(v.get("new")))
             for name, v in sorted(obj.changes.items())),
        )
        return format_html(
            '<table style="border-collapse:collapse;width:100%">'
            "<thead><tr><th style='text-align:left'>Field</th><th style='text-align:left'>Before</th>"
            "<th style='text-align:left'>After</th></tr></thead><tbody>{}</tbody></table>",
            rows,
        )


# ---- audit changes to staff accounts and permissions too ---------------------------------
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class AuditedUserAdmin(AuditedModelAdmin, DjangoUserAdmin):
    audit_exclude = ("password",)   # password hashes are never written to the log


@admin.register(Group)
class AuditedGroupAdmin(AuditedModelAdmin, DjangoGroupAdmin):
    pass
