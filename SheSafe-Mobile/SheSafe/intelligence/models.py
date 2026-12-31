from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class CrimeCategory(models.Model):
    """Official or community-mapped safety / crime categories."""

    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    is_official = models.BooleanField(
        default=True,
        help_text="True for NCRB/MHA official crime heads; False for general community hazard tags.",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Crime Categories"

    def to_dict(self):
        return {
            "id": self.id,
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "is_official": self.is_official,
        }

    def __str__(self):
        return self.name


class SafetyZone(models.Model):
    """
    Aggregated geographical area (state, district, or city region) used for
    map visualization. Never represents a victim's private address.
    """

    LEVEL_CHOICES = [
        ("national", "National"),
        ("state", "State"),
        ("district", "District"),
        ("city", "City / Region"),
    ]

    RISK_LEVEL_CHOICES = [
        ("high", "Red — Comparatively High Reported Activity"),
        ("moderate", "Orange — Moderate Reported Activity"),
        ("low", "Green — No Significant Incidents in Available Dataset"),
    ]

    name = models.CharField(max_length=120)
    state = models.CharField(max_length=100)
    district = models.CharField(max_length=100, blank=True, default="")
    geo_level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default="state")
    latitude = models.FloatField()
    longitude = models.FloatField()
    radius_meters = models.PositiveIntegerField(default=25000)
    risk_level = models.CharField(max_length=20, choices=RISK_LEVEL_CHOICES, default="moderate")
    safety_recommendations = models.TextField(
        blank=True,
        default="Stay on well-lit main roads, share your check-in timer with a trusted contact, and keep 112/181 accessible.",
    )
    source_note = models.CharField(max_length=255, blank=True, default="NCRB Crime in India")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state", "name"]
        unique_together = ("name", "state", "geo_level")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "district": self.district,
            "geo_level": self.geo_level,
            "geo_level_label": self.get_geo_level_display(),
            "latitude": self.latitude,
            "longitude": self.longitude,
            "radius_meters": self.radius_meters,
            "risk_level": self.risk_level,
            "risk_level_label": self.get_risk_level_display(),
            "safety_recommendations": self.safety_recommendations,
            "source_note": self.source_note,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __str__(self):
        return f"{self.name} ({self.get_geo_level_display()})"


class HistoricalCrimeRecord(models.Model):
    """
    Yearly aggregated crime statistics sourced from official public publications
    (e.g., NCRB Crime in India, Ministry of Home Affairs, State Police reports).
    Never contains victim PII or fabricated location markers.
    """

    GEO_LEVEL_CHOICES = [
        ("national", "National"),
        ("state", "State"),
        ("district", "District"),
    ]

    year = models.PositiveIntegerField(db_index=True)
    state = models.CharField(max_length=100, db_index=True)
    district = models.CharField(max_length=100, blank=True, default="", db_index=True)
    geo_level = models.CharField(max_length=20, choices=GEO_LEVEL_CHOICES, default="state")
    category = models.ForeignKey(
        CrimeCategory,
        on_delete=models.PROTECT,
        related_name="historical_records",
    )
    reported_cases = models.PositiveIntegerField()
    rate_per_lakh = models.FloatField(
        null=True,
        blank=True,
        help_text="Official crime rate per 1 lakh female population (when published).",
    )
    source = models.CharField(max_length=255)
    source_url = models.URLField(blank=True, default="")
    reporting_period = models.CharField(max_length=100, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "state", "district", "category__sort_order"]
        unique_together = ("year", "state", "district", "geo_level", "category", "source")

    def to_dict(self):
        return {
            "id": self.id,
            "year": self.year,
            "state": self.state,
            "district": self.district,
            "geo_level": self.geo_level,
            "geo_level_label": self.get_geo_level_display(),
            "category_slug": self.category.slug,
            "category_name": self.category.name,
            "reported_cases": self.reported_cases,
            "rate_per_lakh": self.rate_per_lakh,
            "source": self.source,
            "source_url": self.source_url,
            "reporting_period": self.reporting_period or f"Calendar Year {self.year}",
            "notes": self.notes,
        }

    def __str__(self):
        scope = self.district or self.state
        return f"{self.year} | {scope} | {self.category.name}: {self.reported_cases:,}"


class SafetyAlertReport(models.Model):
    """
    Community-submitted unsafe-location alert.
    - Always enters status='pending' on submission.
    - Never exposes reporter identity, email, phone, or private victim addresses.
    - Only status='verified' alerts are shown as confirmed public alerts on the map.
    """

    STATUS_CHOICES = [
        ("pending", "Pending Verification"),
        ("verified", "Verified Alert"),
        ("rejected", "Rejected"),
        ("duplicate", "Duplicate / Merged"),
    ]

    SEVERITY_CHOICES = [
        ("low", "Low / Advisory"),
        ("moderate", "Moderate Caution"),
        ("high", "High Caution"),
    ]

    reporter = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="safety_alert_reports",
        help_text="Stored internally for abuse prevention only; never exposed publicly.",
    )
    anonymous_submission = models.BooleanField(default=True)
    category = models.ForeignKey(
        CrimeCategory,
        on_delete=models.PROTECT,
        related_name="alert_reports",
    )
    title = models.CharField(max_length=140, blank=True, default="")
    general_location = models.CharField(
        max_length=200,
        help_text="Public area/landmark only — do NOT include house/flat numbers or victim names.",
    )
    state = models.CharField(max_length=100, blank=True, default="Maharashtra")
    district = models.CharField(max_length=100, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    incident_date = models.DateField()
    incident_time = models.TimeField()
    description = models.TextField(max_length=1000)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default="moderate")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    admin_notes = models.TextField(blank=True, default="")
    verified_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_safety_alerts",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-created_at"]

    def to_public_dict(self):
        """Privacy-safe public representation (never includes reporter info)."""
        return {
            "id": self.id,
            "title": self.title or f"{self.category.name} — {self.general_location}",
            "category_slug": self.category.slug,
            "category_name": self.category.name,
            "general_location": self.general_location,
            "state": self.state,
            "district": self.district,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "incident_date": self.incident_date.isoformat() if self.incident_date else None,
            "incident_time": self.incident_time.strftime("%H:%M") if self.incident_time else None,
            "description": self.description,
            "severity": self.severity,
            "status": self.status,
            "status_label": self.get_status_display(),
            "is_verified": self.status == "verified",
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }

    def __str__(self):
        return f"Alert #{self.id} [{self.get_status_display()}] — {self.general_location}"


class VerificationAuditLog(models.Model):
    """Immutable audit trail of every admin action on SafetyAlertReport."""

    alert = models.ForeignKey(
        SafetyAlertReport,
        on_delete=models.CASCADE,
        related_name="audit_logs",
    )
    admin_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="intelligence_audit_logs",
    )
    action = models.CharField(max_length=60)
    previous_status = models.CharField(max_length=20, blank=True, default="")
    new_status = models.CharField(max_length=20, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        who = self.admin_user.username if self.admin_user else "system"
        return f"Audit #{self.id}: {who} -> Alert #{self.alert_id} ({self.action})"


class EmergencyServiceLocation(models.Model):
    """Publicly known police stations, hospitals, and women help desks."""

    SERVICE_TYPES = [
        ("police", "Police Station"),
        ("hospital", "Hospital / Emergency Medical"),
        ("helpline_desk", "Women Help Desk / One-Stop Centre"),
    ]

    name = models.CharField(max_length=160)
    service_type = models.CharField(max_length=30, choices=SERVICE_TYPES)
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="Maharashtra")
    phone = models.CharField(max_length=30, blank=True, default="112")
    latitude = models.FloatField()
    longitude = models.FloatField()
    source = models.CharField(max_length=200, default="Public Emergency Directory")

    class Meta:
        ordering = ["service_type", "name"]
        unique_together = ("name", "service_type", "latitude", "longitude")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "service_type": self.service_type,
            "service_type_label": self.get_service_type_display(),
            "city": self.city,
            "state": self.state,
            "phone": self.phone,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "source": self.source,
        }

    def __str__(self):
        return f"{self.name} ({self.get_service_type_display()})"
