from django.utils import timezone
from django.contrib import admin, messages
from django.shortcuts import redirect, render
from django.urls import path
import csv
import io
import json

from .models import (
    CrimeCategory,
    EmergencyServiceLocation,
    HistoricalCrimeRecord,
    SafetyAlertReport,
    SafetyZone,
    VerificationAuditLog,
)


@admin.register(CrimeCategory)
class CrimeCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_official", "sort_order")
    list_filter = ("is_official",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "slug")


@admin.register(SafetyZone)
class SafetyZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "state", "geo_level", "risk_level", "latitude", "longitude", "updated_at")
    list_filter = ("geo_level", "risk_level", "state")
    search_fields = ("name", "state", "district", "source_note")


@admin.register(HistoricalCrimeRecord)
class HistoricalCrimeRecordAdmin(admin.ModelAdmin):
    list_display = ("year", "state", "district", "geo_level", "category", "reported_cases", "rate_per_lakh", "source")
    list_filter = ("year", "geo_level", "state", "category")
    search_fields = ("state", "district", "source", "category__name")
    change_list_template = "admin/intelligence/historicalcrimerecord_changelist.html"

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "import/",
                self.admin_site.admin_view(self.import_dataset_view),
                name="intelligence_historicalcrimerecord_import",
            ),
        ]
        return custom + urls

    def import_dataset_view(self, request):
        if request.method == "POST" and request.FILES.get("dataset_file"):
            uploaded = request.FILES["dataset_file"]
            name = (uploaded.name or "").lower()
            raw = uploaded.read().decode("utf-8-sig")
            rows = []

            try:
                if name.endswith(".json"):
                    parsed = json.loads(raw)
                    if not isinstance(parsed, list):
                        raise ValueError("JSON file must contain a list of record objects.")
                    rows = parsed
                elif name.endswith(".csv"):
                    reader = csv.DictReader(io.StringIO(raw))
                    rows = list(reader)
                else:
                    raise ValueError("Only .csv or .json files are supported.")
            except Exception as exc:
                messages.error(request, f"Could not parse file: {exc}")
                return redirect("..")

            created = 0
            updated = 0
            skipped = 0
            for row in rows:
                try:
                    year = int(row["year"])
                    if year < 1950 or year > 2100:
                        skipped += 1
                        continue
                    state = str(row.get("state") or "").strip()
                    district = str(row.get("district") or "").strip()
                    geo_level = str(row.get("geo_level") or ("district" if district else "state")).strip().lower()
                    if geo_level not in {"national", "state", "district"}:
                        geo_level = "state"
                    cat_name = str(row.get("category") or row.get("category_name") or "").strip()
                    cat_slug = str(row.get("category_slug") or cat_name.lower().replace(" ", "-").replace("&", "and")).strip()[:60]
                    reported_cases = int(row["reported_cases"])
                    source = str(row.get("source") or "Admin Dataset Import").strip()
                    source_url = str(row.get("source_url") or "").strip()
                    reporting_period = str(row.get("reporting_period") or f"Calendar Year {year}").strip()
                    rate_raw = row.get("rate_per_lakh")
                    rate_per_lakh = float(rate_raw) if rate_raw not in (None, "") else None
                    notes = str(row.get("notes") or "").strip()

                    if not state or not cat_slug or reported_cases < 0:
                        skipped += 1
                        continue

                    category, _ = CrimeCategory.objects.get_or_create(
                        slug=cat_slug,
                        defaults={"name": cat_name or cat_slug.replace("-", " ").title()},
                    )
                    _, was_created = HistoricalCrimeRecord.objects.update_or_create(
                        year=year,
                        state=state,
                        district=district,
                        geo_level=geo_level,
                        category=category,
                        source=source,
                        defaults={
                            "reported_cases": reported_cases,
                            "rate_per_lakh": rate_per_lakh,
                            "source_url": source_url,
                            "reporting_period": reporting_period,
                            "notes": notes,
                        },
                    )
                    if was_created:
                        created += 1
                    else:
                        updated += 1
                except Exception:
                    skipped += 1

            messages.success(
                request,
                f"Import complete: {created} created, {updated} updated, {skipped} skipped.",
            )
            return redirect("..")

        context = {
            **self.admin_site.each_context(request),
            "title": "Import Historical Crime Dataset (CSV / JSON)",
            "opts": self.model._meta,
        }
        return render(request, "admin/intelligence/import_dataset.html", context)


class VerificationAuditLogInline(admin.TabularInline):
    model = VerificationAuditLog
    extra = 0
    readonly_fields = ("admin_user", "action", "previous_status", "new_status", "notes", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


def _transition_alerts(modeladmin, request, queryset, new_status, action_label):
    now = timezone.now()
    count = 0
    for alert in queryset:
        old_status = alert.status
        if old_status == new_status:
            continue
        alert.status = new_status
        if new_status == "verified":
            alert.verified_by = request.user
            alert.verified_at = now
        alert.save(update_fields=["status", "verified_by", "verified_at", "updated_at"])
        VerificationAuditLog.objects.create(
            alert=alert,
            admin_user=request.user,
            action=action_label,
            previous_status=old_status,
            new_status=new_status,
            notes=f"Bulk admin action by {request.user.username}.",
        )
        count += 1
    modeladmin.message_user(request, f"{count} alert(s) updated to {new_status} (logged in audit trail).")


@admin.register(SafetyAlertReport)
class SafetyAlertReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "general_location",
        "district",
        "state",
        "category",
        "severity",
        "status",
        "incident_date",
        "verified_by",
        "updated_at",
    )
    list_filter = ("status", "severity", "category", "state")
    search_fields = ("general_location", "district", "title", "description")
    readonly_fields = ("created_at", "updated_at", "verified_by", "verified_at")
    inlines = [VerificationAuditLogInline]
    actions = ["mark_verified", "mark_rejected", "mark_duplicate"]

    @admin.action(description="Verify & Publish selected alerts on map")
    def mark_verified(self, request, queryset):
        _transition_alerts(self, request, queryset, "verified", "approved_and_verified")

    @admin.action(description="Reject selected alerts")
    def mark_rejected(self, request, queryset):
        _transition_alerts(self, request, queryset, "rejected", "rejected")

    @admin.action(description="Mark selected alerts as duplicate")
    def mark_duplicate(self, request, queryset):
        _transition_alerts(self, request, queryset, "duplicate", "marked_duplicate")

    def save_model(self, request, obj, form, change):
        old_status = ""
        if change and obj.pk:
            prev = SafetyAlertReport.objects.filter(pk=obj.pk).only("status").first()
            old_status = prev.status if prev else ""
        if obj.status == "verified" and old_status != "verified":
            obj.verified_by = request.user
            obj.verified_at = timezone.now()
        super().save_model(request, obj, form, change)
        if change and old_status != obj.status:
            VerificationAuditLog.objects.create(
                alert=obj,
                admin_user=request.user,
                action="status_changed",
                previous_status=old_status,
                new_status=obj.status,
                notes=obj.admin_notes or f"Updated in admin form by {request.user.username}.",
            )


@admin.register(VerificationAuditLog)
class VerificationAuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "alert", "admin_user", "action", "previous_status", "new_status", "created_at")
    list_filter = ("action", "new_status", "created_at")
    readonly_fields = ("alert", "admin_user", "action", "previous_status", "new_status", "notes", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(EmergencyServiceLocation)
class EmergencyServiceLocationAdmin(admin.ModelAdmin):
    list_display = ("name", "service_type", "city", "state", "phone", "latitude", "longitude")
    list_filter = ("service_type", "state", "city")
    search_fields = ("name", "city", "phone")
