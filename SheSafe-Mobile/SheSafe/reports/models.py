from django.contrib.auth.models import User
from django.db import models


class SafetyReport(models.Model):
    REPORT_TYPES = [
        ("harassment", "Harassment"),
        ("unsafe_location", "Unsafe Location"),
        ("cyber_safety", "Cyber Safety"),
        ("transport", "Transportation Safety"),
        ("domestic", "Domestic Safety"),
        ("other", "Other"),
    ]

    STATUS_CHOICES = [
        ("submitted", "Submitted"),
        ("under_review", "Under Review"),
        ("resolved", "Resolved"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="safety_reports",
    )

    report_type = models.CharField(
        max_length=50,
        choices=REPORT_TYPES,
    )

    incident_date = models.DateField()

    incident_time = models.TimeField()

    location = models.CharField(max_length=255)

    description = models.TextField()

    evidence = models.FileField(
        upload_to="reports/",
        blank=True,
        null=True,
    )

    evidence_original_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    evidence_size = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="submitted",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def to_dict(self):
        return {
            "id": self.id,
            "report_type": self.report_type,
            "report_type_label": self.get_report_type_display(),
            "incident_date": self.incident_date.isoformat() if self.incident_date else None,
            "incident_time": self.incident_time.strftime("%H:%M") if self.incident_time else None,
            "location": self.location,
            "description": self.description,
            "has_evidence": bool(self.evidence),
            "evidence_name": self.evidence_original_name or (self.evidence.name.split("/")[-1] if self.evidence else ""),
            "evidence_size": self.evidence_size,
            "evidence_url": f"/api/reports/{self.id}/evidence/" if self.evidence else None,
            "status": self.status,
            "status_label": self.get_status_display(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __str__(self):
        return f"Report #{self.id} - {self.user.username}"
