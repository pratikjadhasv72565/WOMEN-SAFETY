from django.contrib.auth.models import User
from django.db import models


class TrustedContact(models.Model):
    RELATIONSHIP_CHOICES = [
        ("parent", "Parent"),
        ("sibling", "Sibling"),
        ("friend", "Friend"),
        ("relative", "Relative"),
        ("guardian", "Guardian"),
        ("other", "Other"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="trusted_contacts",
    )

    name = models.CharField(max_length=100)

    phone = models.CharField(max_length=20)

    relationship = models.CharField(
        max_length=20,
        choices=RELATIONSHIP_CHOICES,
    )

    is_primary = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "name"]

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "relationship": self.relationship,
            "relationship_label": self.get_relationship_display(),
            "is_primary": self.is_primary,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __str__(self):
        return f"{self.name} - {self.phone}"


class SOSAlert(models.Model):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("resolved", "Resolved"),
        ("cancelled", "Cancelled"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sos_alerts",
    )

    target_contact = models.ForeignKey(
        TrustedContact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sos_alerts",
    )

    contact_name = models.CharField(max_length=100, blank=True, default="")
    contact_phone = models.CharField(max_length=20, blank=True, default="")

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    accuracy_meters = models.FloatField(null=True, blank=True)
    location_available = models.BooleanField(default=False)

    message = models.TextField(blank=True, default="")

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    client_request_id = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def to_dict(self):
        map_url = (
            f"https://maps.google.com/?q={self.latitude},{self.longitude}"
            if self.latitude is not None and self.longitude is not None
            else ""
        )
        return {
            "id": self.id,
            "status": self.status,
            "is_active": self.is_active,
            "contact_id": self.target_contact_id,
            "contact_name": self.contact_name,
            "contact_phone": self.contact_phone,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "accuracy_meters": self.accuracy_meters,
            "location_available": self.location_available,
            "map_url": map_url,
            "message": self.message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
        }

    def __str__(self):
        return f"SOS #{self.id} - {self.user.username} ({self.status})"
