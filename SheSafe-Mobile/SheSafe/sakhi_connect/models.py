import secrets

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .encryption import decrypt_message_body, encrypt_message_body


ANON_PREFIXES = ("Sakhi", "BraveSoul", "Hope", "Shakti", "Asha", "Noor", "Tara", "Udaan")

AVATAR_CHOICES = [
    ("lotus", "Lotus"),
    ("shield", "Shield"),
    ("star", "Star"),
    ("butterfly", "Butterfly"),
    ("moon", "Crescent Moon"),
    ("sun", "Sunrise"),
    ("heart", "Support Heart"),
    ("dove", "Peace Dove"),
]


def generate_anonymous_username() -> str:
    for _ in range(25):
        prefix = ANON_PREFIXES[secrets.randbelow(len(ANON_PREFIXES))]
        num = 1000 + secrets.randbelow(9000)
        candidate = f"{prefix}_{num}"
        if not AnonymousProfile.objects.filter(anonymous_username=candidate).exists():
            return candidate
    return f"Sakhi_{secrets.token_hex(3).upper()}"


class AnonymousProfile(models.Model):
    """
    Anonymous community identity linked 1-to-1 with Django User.
    Public APIs only expose anonymous_username, avatar_key, bio, and availability.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="sakhi_profile",
    )
    anonymous_username = models.CharField(max_length=40, unique=True, db_index=True)
    avatar_key = models.CharField(max_length=20, choices=AVATAR_CHOICES, default="lotus")
    bio = models.CharField(
        max_length=160,
        blank=True,
        default="Here to support & listen safely.",
    )
    is_available = models.BooleanField(default=True)
    is_suspended = models.BooleanField(default=False)
    suspension_reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-last_seen_at"]

    @classmethod
    def get_or_create_for_user(cls, user):
        profile = cls.objects.filter(user=user).first()
        if profile is None:
            profile = cls.objects.create(
                user=user,
                anonymous_username=generate_anonymous_username(),
            )
        return profile

    def to_public_dict(self):
        """Never includes user.id, user.username, email, phone, or internal PK."""
        return {
            "anonymous_username": self.anonymous_username,
            "avatar_key": self.avatar_key,
            "bio": self.bio,
            "is_available": self.is_available,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
        }

    def __str__(self):
        return self.anonymous_username


class ChatRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
        ("cancelled", "Cancelled"),
    ]

    sender = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="sent_chat_requests",
    )
    recipient = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="received_chat_requests",
    )
    intro_note = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "status"]),
            models.Index(fields=["sender", "status"]),
        ]

    def clean(self):
        if self.sender_id and self.recipient_id and self.sender_id == self.recipient_id:
            raise ValidationError("Cannot send a chat request to yourself.")

    def to_dict(self, viewer_profile):
        is_incoming = self.recipient_id == viewer_profile.id
        peer = self.sender if is_incoming else self.recipient
        return {
            "id": self.id,
            "direction": "incoming" if is_incoming else "outgoing",
            "peer": peer.to_public_dict(),
            "intro_note": self.intro_note,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
        }

    def __str__(self):
        return f"Request #{self.id}: {self.sender} -> {self.recipient} ({self.status})"


class Conversation(models.Model):
    """
    Strictly one-to-one private conversation between two AnonymousProfiles.
    Canonical ordering (participant_one_id < participant_two_id) prevents duplicate pairs.
    """

    participant_one = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="conversations_as_one",
    )
    participant_two = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="conversations_as_two",
    )
    hidden_by_one = models.BooleanField(default=False)
    hidden_by_two = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        unique_together = ("participant_one", "participant_two")
        constraints = [
            models.CheckConstraint(
                condition=Q(participant_one__lt=models.F("participant_two")),
                name="sakhi_conversation_canonical_pair",
            )
        ]

    @classmethod
    def get_or_create_pair(cls, p1: AnonymousProfile, p2: AnonymousProfile):
        if p1.id == p2.id:
            raise ValueError("Conversation requires two distinct participants.")
        a, b = (p1, p2) if p1.id < p2.id else (p2, p1)
        conv, created = cls.objects.get_or_create(participant_one=a, participant_two=b)
        if not created and (conv.hidden_by_one or conv.hidden_by_two):
            conv.hidden_by_one = False
            conv.hidden_by_two = False
            conv.save(update_fields=["hidden_by_one", "hidden_by_two", "updated_at"])
        return conv, created

    def has_participant(self, profile: AnonymousProfile) -> bool:
        return profile.id in (self.participant_one_id, self.participant_two_id)

    def other_participant(self, profile: AnonymousProfile):
        if profile.id == self.participant_one_id:
            return self.participant_two
        if profile.id == self.participant_two_id:
            return self.participant_one
        return None

    def is_hidden_for(self, profile: AnonymousProfile) -> bool:
        if profile.id == self.participant_one_id:
            return self.hidden_by_one
        if profile.id == self.participant_two_id:
            return self.hidden_by_two
        return True

    def set_hidden_for(self, profile: AnonymousProfile, hidden: bool = True):
        if profile.id == self.participant_one_id:
            self.hidden_by_one = hidden
            self.save(update_fields=["hidden_by_one"])
        elif profile.id == self.participant_two_id:
            self.hidden_by_two = hidden
            self.save(update_fields=["hidden_by_two"])

    def __str__(self):
        return f"Conversation #{self.id} ({self.participant_one} & {self.participant_two})"


class Message(models.Model):
    STATUS_CHOICES = [
        ("sent", "Sent"),
        ("delivered", "Delivered"),
        ("read", "Read"),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="sent_messages",
    )
    encrypted_body = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="sent")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["conversation", "created_at"]),
        ]

    def set_body(self, plaintext: str):
        self.encrypted_body = encrypt_message_body(plaintext)

    def get_body(self) -> str:
        return decrypt_message_body(self.encrypted_body)

    def to_dict(self, viewer_profile):
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "sender_username": self.sender.anonymous_username,
            "sender_avatar": self.sender.avatar_key,
            "is_mine": self.sender_id == viewer_profile.id,
            "body": self.get_body(),
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "read_at": self.read_at.isoformat() if self.read_at else None,
        }

    def __str__(self):
        return f"Msg #{self.id} in Conv #{self.conversation_id}"


class BlockedUser(models.Model):
    blocker = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="blocked_users",
    )
    blocked = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="blocked_by",
    )
    reason = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("blocker", "blocked")
        ordering = ["-created_at"]

    @classmethod
    def is_blocked_between(cls, p1: AnonymousProfile, p2: AnonymousProfile) -> bool:
        return cls.objects.filter(
            Q(blocker=p1, blocked=p2) | Q(blocker=p2, blocked=p1)
        ).exists()

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"


class ChatAbuseReport(models.Model):
    REASON_CHOICES = [
        ("harassment", "Harassment or Bullying"),
        ("pii_request", "Asking for Real Name / Phone / Personal Info"),
        ("spam", "Spam or Scam"),
        ("threats", "Threats or Intimidation"),
        ("impersonation", "Impersonation / Suspicious Account"),
        ("other", "Other"),
    ]

    STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("reviewed", "Reviewed"),
        ("action_taken", "Action Taken (Suspended/Warned)"),
        ("dismissed", "Dismissed"),
    ]

    reporter = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="submitted_abuse_reports",
    )
    reported_profile = models.ForeignKey(
        AnonymousProfile,
        on_delete=models.CASCADE,
        related_name="received_abuse_reports",
    )
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="abuse_reports",
    )
    reason = models.CharField(max_length=30, choices=REASON_CHOICES)
    details = models.TextField(max_length=500)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    admin_notes = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sakhi_reviewed_reports",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def to_reporter_dict(self):
        return {
            "id": self.id,
            "reported_username": self.reported_profile.anonymous_username,
            "reason": self.reason,
            "reason_label": self.get_reason_display(),
            "details": self.details,
            "status": self.status,
            "status_label": self.get_status_display(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __str__(self):
        return f"AbuseReport #{self.id} ({self.reported_profile}) [{self.status}]"
