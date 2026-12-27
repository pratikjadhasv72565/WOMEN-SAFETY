from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from contacts.models import TrustedContact
from SheSafe.validators import (
    MAX_CHECKIN_MESSAGE_LENGTH,
    MAX_CHECKIN_MINUTES,
    MIN_CHECKIN_MINUTES,
)
from .models import SafetyCheckIn


def create_checkin_for_user(user, trusted_contact_name: str, duration_raw, message_text: str = "", contact_id=None):
    """
    Shared check-in creation logic for both web and mobile API.
    Returns (checkin_obj, error_message, status_code).
    """
    # Expire any overdue check-ins before creating a new one
    SafetyCheckIn.expire_overdue(user=user)

    try:
        duration = int(duration_raw)
    except (TypeError, ValueError):
        return None, "Duration must be a whole number of minutes.", 400

    if duration < MIN_CHECKIN_MINUTES or duration > MAX_CHECKIN_MINUTES:
        return (
            None,
            f"Duration must be between {MIN_CHECKIN_MINUTES} and {MAX_CHECKIN_MINUTES} minutes.",
            400,
        )

    contact_obj = None
    if contact_id not in (None, ""):
        try:
            contact_obj = TrustedContact.objects.filter(id=int(contact_id), user=user).first()
        except (ValueError, TypeError):
            return None, "Invalid contact_id.", 400
        if contact_obj is None:
            return None, "Selected contact was not found.", 404

    contact_name = (trusted_contact_name or "").strip()
    if not contact_name and contact_obj is not None:
        contact_name = contact_obj.name
    if not contact_name:
        primary = (
            TrustedContact.objects.filter(user=user, is_primary=True).first()
            or TrustedContact.objects.filter(user=user).first()
        )
        if primary:
            contact_obj = primary
            contact_name = primary.name
        else:
            contact_name = "Emergency Contact"

    if len(contact_name) > 100:
        return None, "Trusted contact name must be 100 characters or fewer.", 400

    clean_message = (message_text or "").strip()
    if len(clean_message) > MAX_CHECKIN_MESSAGE_LENGTH:
        return None, f"Message must be {MAX_CHECKIN_MESSAGE_LENGTH} characters or fewer.", 400

    # Replace any existing active check-in by marking it cancelled
    SafetyCheckIn.objects.filter(user=user, is_active=True, status="active").update(
        is_active=False,
        status="cancelled",
        completed_at=timezone.now(),
    )

    checkin_obj = SafetyCheckIn.objects.create(
        user=user,
        contact=contact_obj,
        trusted_contact=contact_name,
        message=clean_message,
        duration_minutes=duration,
        status="active",
        is_active=True,
    )
    return checkin_obj, None, 201


@login_required
def checkin(request):
    SafetyCheckIn.expire_overdue(user=request.user)

    if request.method == "POST":
        checkin_obj, error, _ = create_checkin_for_user(
            user=request.user,
            trusted_contact_name=request.POST.get("trusted_contact", ""),
            duration_raw=request.POST.get("duration", ""),
            message_text=request.POST.get("message", ""),
            contact_id=request.POST.get("contact_id"),
        )
        if error:
            messages.error(request, error)
        else:
            messages.success(
                request,
                f"Safety check-in started for {checkin_obj.duration_minutes} minutes. Remember to mark yourself safe when you arrive.",
            )
        return redirect("checkin")

    active_checkin = (
        SafetyCheckIn.objects.filter(user=request.user, is_active=True, status="active")
        .order_by("-started_at")
        .first()
    )
    recent_checkins = (
        SafetyCheckIn.objects.filter(user=request.user)
        .order_by("-started_at")[:8]
    )
    contacts = TrustedContact.objects.filter(user=request.user).order_by("-is_primary", "name")

    return render(
        request,
        "checkin.html",
        {
            "active_checkin": active_checkin,
            "recent_checkins": recent_checkins,
            "contacts": contacts,
        },
    )


@login_required
@require_POST
def complete_checkin(request, checkin_id):
    SafetyCheckIn.expire_overdue(user=request.user)
    checkin_obj = get_object_or_404(SafetyCheckIn, id=checkin_id, user=request.user)

    if checkin_obj.is_active and checkin_obj.status == "active":
        checkin_obj.is_active = False
        checkin_obj.status = "completed"
        checkin_obj.completed_at = timezone.now()
        checkin_obj.save(update_fields=["is_active", "status", "completed_at"])
        messages.success(request, "Glad you are safe! Your check-in has been marked completed.")
    else:
        messages.info(request, f"This check-in is already {checkin_obj.get_status_display().lower()}.")

    return redirect("checkin")


@login_required
@require_POST
def cancel_checkin(request, checkin_id):
    SafetyCheckIn.expire_overdue(user=request.user)
    checkin_obj = get_object_or_404(SafetyCheckIn, id=checkin_id, user=request.user)

    if checkin_obj.is_active and checkin_obj.status == "active":
        checkin_obj.is_active = False
        checkin_obj.status = "cancelled"
        checkin_obj.completed_at = timezone.now()
        checkin_obj.save(update_fields=["is_active", "status", "completed_at"])
        messages.info(request, "Your safety check-in has been cancelled.")
    else:
        messages.info(request, f"This check-in is already {checkin_obj.get_status_display().lower()}.")

    return redirect("checkin")
