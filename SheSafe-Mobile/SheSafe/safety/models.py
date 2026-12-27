import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class SafetyCheckIn(models.Model):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("completed", "Completed"),
        ("expired", "Expired"),
        ("cancelled", "Cancelled"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="safety_checkins",
    )

    contact = models.ForeignKey(
        "contacts.TrustedContact",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="checkins",
    )

    trusted_contact = models.CharField(max_length=100)

    message = models.TextField(blank=True)

    duration_minutes = models.PositiveIntegerField()

    started_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField(null=True, blank=True)

    completed_at = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
    )

    class Meta:
        ordering = ["-started_at"]

    def save(self, *args, **kwargs):
        # Sync expires_at if started_at exists or set it right after creation
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and self.expires_at is None and self.started_at is not None:
            self.expires_at = self.started_at + timedelta(minutes=self.duration_minutes)
            SafetyCheckIn.objects.filter(pk=self.pk).update(expires_at=self.expires_at)

    @property
    def computed_expires_at(self):
        if self.expires_at:
            return self.expires_at
        if self.started_at:
            return self.started_at + timedelta(minutes=self.duration_minutes)
        return None

    @property
    def remaining_seconds(self) -> int:
        if self.status != "active" or not self.is_active:
            return 0
        exp = self.computed_expires_at
        if not exp:
            return 0
        return max(0, int((exp - timezone.now()).total_seconds()))

    @classmethod
    def expire_overdue(cls, user=None) -> int:
        """
        Mark any active check-ins past their expiry time as 'expired'.
        Returns the number of check-ins transitioned.
        """
        now = timezone.now()
        qs = cls.objects.filter(is_active=True, status="active")
        if user is not None:
            qs = qs.filter(user=user)

        expired_count = 0
        for obj in qs:
            exp = obj.computed_expires_at
            if exp and exp <= now:
                obj.is_active = False
                obj.status = "expired"
                if obj.expires_at is None:
                    obj.expires_at = exp
                obj.save(update_fields=["is_active", "status", "expires_at"])
                expired_count += 1
        return expired_count

    def to_dict(self):
        exp = self.computed_expires_at
        return {
            "id": self.id,
            "trusted_contact": self.trusted_contact,
            "contact_id": self.contact_id,
            "message": self.message,
            "duration_minutes": self.duration_minutes,
            "status": self.status,
            "is_active": self.is_active,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "expires_at": exp.isoformat() if exp else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "remaining_seconds": self.remaining_seconds,
            "server_time": timezone.now().isoformat(),
            # Honest disclosure: server tracks expiry only; no automated SMS/dispatch gateway.
            "auto_alert_enabled": False,
        }

    def __str__(self):
        return f"{self.user.username} - Check-In ({self.status})"


class UserProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    def __str__(self):
        return f"{self.user.username} ({self.phone_number})"


class AuthToken(models.Model):
    """
    Opaque Bearer token for mobile API authentication.
    Only the SHA-256 hash is stored in the database; the raw token is returned
    exactly once when issued.
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="auth_tokens",
    )
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    token_prefix = models.CharField(max_length=8)
    device_name = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue(cls, user: User, device_name: str = ""):
        raw_token = secrets.token_urlsafe(32)
        ttl_days = getattr(settings, "AUTH_TOKEN_TTL_DAYS", 30)
        expires_at = timezone.now() + timedelta(days=ttl_days)
        token_obj = cls.objects.create(
            user=user,
            key_hash=cls.hash_token(raw_token),
            token_prefix=raw_token[:8],
            device_name=(device_name or "")[:100],
            expires_at=expires_at,
        )
        return raw_token, token_obj

    @classmethod
    def authenticate(cls, raw_token: str):
        if not raw_token or len(raw_token) < 16:
            return None, None
        key_hash = cls.hash_token(raw_token)
        token_obj = cls.objects.select_related("user").filter(key_hash=key_hash).first()
        if token_obj is None:
            return None, None
        if not token_obj.user.is_active:
            return None, None
        now = timezone.now()
        if token_obj.expires_at <= now:
            token_obj.delete()
            return None, None
        # Update last_used_at without hammering DB on every rapid request
        if token_obj.last_used_at is None or (now - token_obj.last_used_at).total_seconds() > 60:
            cls.objects.filter(pk=token_obj.pk).update(last_used_at=now)
        return token_obj.user, token_obj

    def __str__(self):
        return f"Token({self.token_prefix}…) for {self.user.username}"
