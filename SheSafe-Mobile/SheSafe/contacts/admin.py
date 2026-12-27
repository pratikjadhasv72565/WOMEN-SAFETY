from django.contrib import admin
from .models import SOSAlert, TrustedContact


@admin.register(TrustedContact)
class TrustedContactAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "name", "phone", "relationship", "is_primary", "created_at")
    list_filter = ("relationship", "is_primary")
    search_fields = ("name", "phone", "user__username")


@admin.register(SOSAlert)
class SOSAlertAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "contact_name",
        "contact_phone",
        "location_available",
        "latitude",
        "longitude",
        "status",
        "is_active",
        "created_at",
    )
    list_filter = ("status", "is_active", "location_available", "created_at")
    search_fields = ("user__username", "contact_name", "contact_phone")
    readonly_fields = ("created_at", "resolved_at")
