from django.contrib import admin
from .models import AuthToken, SafetyCheckIn, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone_number", "created_at")
    search_fields = ("user__username", "user__email", "phone_number")


@admin.register(SafetyCheckIn)
class SafetyCheckInAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "trusted_contact",
        "duration_minutes",
        "status",
        "started_at",
        "expires_at",
        "is_active",
        "completed_at",
    )
    list_filter = ("status", "is_active", "started_at")
    search_fields = ("user__username", "trusted_contact")


@admin.register(AuthToken)
class AuthTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "token_prefix", "device_name", "created_at", "expires_at", "last_used_at")
    search_fields = ("user__username", "device_name", "token_prefix")
    readonly_fields = ("key_hash", "token_prefix", "created_at", "last_used_at")
