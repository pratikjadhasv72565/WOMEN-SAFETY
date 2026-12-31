from django.contrib import admin
from django.utils import timezone

from .models import (
    AnonymousProfile,
    BlockedUser,
    ChatAbuseReport,
    ChatRequest,
    Conversation,
)


@admin.register(AnonymousProfile)
class AnonymousProfileAdmin(admin.ModelAdmin):
    list_display = (
        "anonymous_username",
        "avatar_key",
        "is_available",
        "is_suspended",
        "created_at",
        "last_seen_at",
    )
    list_filter = ("is_suspended", "is_available", "avatar_key")
    search_fields = ("anonymous_username",)
    readonly_fields = ("user", "anonymous_username", "created_at", "last_seen_at")
    actions = ["suspend_accounts", "unsuspend_accounts"]

    @admin.action(description="Suspend selected anonymous accounts")
    def suspend_accounts(self, request, queryset):
        count = queryset.update(is_suspended=True, suspension_reason=f"Suspended by {request.user.username}")
        self.message_user(request, f"Suspended {count} account(s).")

    @admin.action(description="Unsuspend selected anonymous accounts")
    def unsuspend_accounts(self, request, queryset):
        count = queryset.update(is_suspended=False, suspension_reason="")
        self.message_user(request, f"Unsuspended {count} account(s).")


@admin.register(ChatRequest)
class ChatRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "sender", "recipient", "status", "created_at", "responded_at")
    list_filter = ("status", "created_at")
    readonly_fields = ("sender", "recipient", "intro_note", "created_at", "responded_at")


@admin.register(ChatAbuseReport)
class ChatAbuseReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "reporter",
        "reported_profile",
        "reason",
        "status",
        "reviewed_by",
        "created_at",
    )
    list_filter = ("status", "reason", "created_at")
    search_fields = ("reporter__anonymous_username", "reported_profile__anonymous_username", "details")
    readonly_fields = ("reporter", "reported_profile", "conversation", "created_at", "reviewed_by", "reviewed_at")
    actions = ["mark_reviewed", "suspend_reported_accounts", "dismiss_reports"]

    @admin.action(description="Mark selected reports as Reviewed")
    def mark_reviewed(self, request, queryset):
        count = queryset.update(status="reviewed", reviewed_by=request.user, reviewed_at=timezone.now())
        self.message_user(request, f"Marked {count} report(s) as reviewed.")

    @admin.action(description="Take Action: Suspend reported anonymous accounts")
    def suspend_reported_accounts(self, request, queryset):
        now = timezone.now()
        count = 0
        for rep in queryset.select_related("reported_profile"):
            rep.reported_profile.is_suspended = True
            rep.reported_profile.suspension_reason = f"Moderation action on Abuse Report #{rep.id}"
            rep.reported_profile.save(update_fields=["is_suspended", "suspension_reason"])
            rep.status = "action_taken"
            rep.reviewed_by = request.user
            rep.reviewed_at = now
            rep.save(update_fields=["status", "reviewed_by", "reviewed_at"])
            count += 1
        self.message_user(request, f"Action taken on {count} report(s) and accounts suspended.")

    @admin.action(description="Dismiss selected reports")
    def dismiss_reports(self, request, queryset):
        count = queryset.update(status="dismissed", reviewed_by=request.user, reviewed_at=timezone.now())
        self.message_user(request, f"Dismissed {count} report(s).")


@admin.register(BlockedUser)
class BlockedUserAdmin(admin.ModelAdmin):
    list_display = ("id", "blocker", "blocked", "reason", "created_at")
    readonly_fields = ("blocker", "blocked", "reason", "created_at")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """Metadata only — private message bodies are NOT exposed in Django Admin."""

    list_display = ("id", "participant_one", "participant_two", "created_at", "updated_at")
    readonly_fields = ("participant_one", "participant_two", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False
