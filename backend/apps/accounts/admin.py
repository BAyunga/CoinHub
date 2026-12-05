from django.contrib import admin

from apps.audit.mixins import AuditedModelAdmin
from .models import StaffProfile


@admin.register(StaffProfile)
class StaffProfileAdmin(AuditedModelAdmin, admin.ModelAdmin):
    list_display = ("user", "role", "phone", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "phone")
    readonly_fields = ("created_at", "updated_at")
