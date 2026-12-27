from datetime import timedelta
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from SheSafe.validators import (
    MAX_CONTACT_NAME_LENGTH,
    SOS_DEDUP_WINDOW_SECONDS,
    normalize_phone,
    validate_coordinates,
    validate_phone_number,
)
from .models import SOSAlert, TrustedContact


VALID_RELATIONSHIPS = {code for code, _ in TrustedContact.RELATIONSHIP_CHOICES}


def build_emergency_message(user_display: str, contact_name: str, latitude, longitude):
    """Build emergency SMS text and Google Maps URL when valid GPS coordinates exist."""
    if latitude is not None and longitude is not None:
        map_url = f"https://maps.google.com/?q={latitude},{longitude}"
        message = (
            f"EMERGENCY SOS\n"
            f"Hi {contact_name}, {user_display} needs immediate help!\n\n"
            f"Live GPS location:\n"
            f"{map_url}\n\n"
            f"Please call {user_display} right away or check the location above.\n"
            f"-- Prepared via Nari Suraksha & Sahayata Portal"
        )
    else:
        map_url = ""
        message = (
            f"EMERGENCY SOS\n"
            f"Hi {contact_name}, {user_display} needs immediate help!\n\n"
            f"GPS location was unavailable when this alert was triggered.\n"
            f"Please call {user_display} right away!\n"
            f"-- Prepared via Nari Suraksha & Sahayata Portal"
        )
    return message, map_url


def create_or_dedup_sos(user, contact_id=None, lat_raw=None, lng_raw=None, accuracy_raw=None, client_request_id=None):
    """
    Shared SOS creation logic used by both web and mobile API endpoints.
    Validates coordinates, resolves target contact owned by user, and prevents
    accidental duplicate SOS submissions within SOS_DEDUP_WINDOW_SECONDS or by
    matching client_request_id.
    Returns (alert_payload_dict, error_message, status_code).
    """
    has_coords, latitude, longitude, accuracy, coord_err = validate_coordinates(
        lat_raw, lng_raw, accuracy_raw
    )
    if coord_err:
        return None, coord_err, 400

    # Resolve target contact strictly within the authenticated user's contacts
    target_contact = None
    if contact_id not in (None, ""):
        try:
            target_contact = TrustedContact.objects.filter(
                id=int(contact_id),
                user=user,
            ).first()
        except (ValueError, TypeError):
            return None, "Invalid contact_id.", 400
        if target_contact is None:
            return None, "Selected contact was not found in your trusted contacts.", 404

    if target_contact is None:
        target_contact = TrustedContact.objects.filter(user=user, is_primary=True).first()
    if target_contact is None:
        target_contact = TrustedContact.objects.filter(user=user).first()

    if target_contact:
        contact_name = target_contact.name
        display_phone = target_contact.phone
        relationship = target_contact.get_relationship_display()
        has_primary = True
    else:
        contact_name = "National Emergency Services"
        display_phone = "112"
        relationship = "Emergency Services"
        has_primary = False

    clean_phone = normalize_phone(display_phone)
    emergency_message, map_url = build_emergency_message(
        user.username, contact_name, latitude, longitude
    )

    # Deduplication check: matching client_request_id OR rapid repeat within window
    existing_alert = None
    clean_req_id = (str(client_request_id).strip()[:64] if client_request_id else None)
    if clean_req_id:
        existing_alert = SOSAlert.objects.filter(
            user=user,
            client_request_id=clean_req_id,
        ).first()

    if existing_alert is None:
        cutoff = timezone.now() - timedelta(seconds=SOS_DEDUP_WINDOW_SECONDS)
        recent = SOSAlert.objects.filter(
            user=user,
            is_active=True,
            status="active",
            target_contact=target_contact,
            created_at__gte=cutoff,
        ).order_by("-created_at").first()
        if recent is not None:
            # If the recent alert lacked GPS and this request now supplies GPS, enrich it
            # instead of creating a duplicate row.
            if not recent.location_available and has_coords:
                recent.latitude = latitude
                recent.longitude = longitude
                recent.accuracy_meters = accuracy
                recent.location_available = True
                recent.message = emergency_message
                recent.save(
                    update_fields=[
                        "latitude",
                        "longitude",
                        "accuracy_meters",
                        "location_available",
                        "message",
                    ]
                )
            existing_alert = recent

    deduplicated = existing_alert is not None
    if existing_alert is not None:
        alert = existing_alert
        # Recompute message & map_url from persisted alert coordinates
        emergency_message, map_url = build_emergency_message(
            user.username, alert.contact_name or contact_name, alert.latitude, alert.longitude
        )
        latitude = alert.latitude
        longitude = alert.longitude
        has_coords = alert.location_available
        accuracy = alert.accuracy_meters
    else:
        alert = SOSAlert.objects.create(
            user=user,
            target_contact=target_contact,
            contact_name=contact_name,
            contact_phone=clean_phone,
            latitude=latitude,
            longitude=longitude,
            accuracy_meters=accuracy,
            location_available=has_coords,
            message=emergency_message,
            status="active",
            is_active=True,
            client_request_id=clean_req_id,
        )

    payload = {
        "success": True,
        "alert_id": alert.id,
        "alert": alert.to_dict(),
        "deduplicated": deduplicated,
        "message": emergency_message,
        "latitude": latitude,
        "longitude": longitude,
        "accuracy_meters": accuracy,
        "location_available": has_coords,
        "contact_name": alert.contact_name or contact_name,
        "relationship": relationship,
        "phone": clean_phone,
        "display_phone": display_phone,
        "has_primary": has_primary,
        "map_url": map_url,
        "tel_url": f"tel:{clean_phone}",
        "sms_url": f"sms:{clean_phone}?body={quote(emergency_message)}",
        # Honest status: server logged the alert; SMS is NOT sent automatically by backend.
        "sms_delivery_status": "composer_only",
        "notice": (
            "SOS event logged on server. Opening your SMS app or dialer does NOT confirm "
            "that a message was sent or delivered — please tap Send in your SMS app or complete the call."
        ),
    }
    return payload, None, 200


@login_required
def trusted_contacts(request):
    contacts = TrustedContact.objects.filter(user=request.user).order_by("-is_primary", "name")
    recent_alerts = SOSAlert.objects.filter(user=request.user).order_by("-created_at")[:5]
    return render(
        request,
        "trusted_contacts.html",
        {
            "contacts": contacts,
            "relationship_choices": TrustedContact.RELATIONSHIP_CHOICES,
            "recent_alerts": recent_alerts,
        },
    )


@login_required
@require_POST
def add_contact(request):
    name = request.POST.get("name", "").strip()
    phone = request.POST.get("phone", "").strip()
    relationship = request.POST.get("relationship", "").strip().lower()
    is_primary = request.POST.get("is_primary") in ["on", "true", "1", True]

    if not name:
        messages.error(request, "Contact name is required.")
        return redirect("trusted_contacts")
    if len(name) > MAX_CONTACT_NAME_LENGTH:
        messages.error(request, f"Contact name must be under {MAX_CONTACT_NAME_LENGTH} characters.")
        return redirect("trusted_contacts")

    ok, normalized_phone, phone_err = validate_phone_number(phone)
    if not ok:
        messages.error(request, phone_err)
        return redirect("trusted_contacts")

    if relationship not in VALID_RELATIONSHIPS:
        messages.error(request, "Please select a valid relationship.")
        return redirect("trusted_contacts")

    existing_count = TrustedContact.objects.filter(user=request.user).count()
    if existing_count == 0:
        is_primary = True

    if is_primary:
        TrustedContact.objects.filter(user=request.user).update(is_primary=False)

    TrustedContact.objects.create(
        user=request.user,
        name=name,
        phone=normalized_phone,
        relationship=relationship,
        is_primary=is_primary,
    )
    messages.success(request, f"Added {name} to your trusted contacts.")
    return redirect("trusted_contacts")


@login_required
@require_POST
def edit_contact(request, contact_id):
    contact = get_object_or_404(TrustedContact, id=contact_id, user=request.user)

    name = request.POST.get("name", "").strip()
    phone = request.POST.get("phone", "").strip()
    relationship = request.POST.get("relationship", "").strip().lower()
    is_primary = request.POST.get("is_primary") in ["on", "true", "1", True]

    if not name or len(name) > MAX_CONTACT_NAME_LENGTH:
        messages.error(request, "Please provide a valid contact name.")
        return redirect("trusted_contacts")

    ok, normalized_phone, phone_err = validate_phone_number(phone)
    if not ok:
        messages.error(request, phone_err)
        return redirect("trusted_contacts")

    if relationship not in VALID_RELATIONSHIPS:
        messages.error(request, "Please select a valid relationship.")
        return redirect("trusted_contacts")

    contact.name = name
    contact.phone = normalized_phone
    contact.relationship = relationship
    if is_primary:
        TrustedContact.objects.filter(user=request.user).exclude(pk=contact.pk).update(is_primary=False)
        contact.is_primary = True
    contact.save()

    messages.success(request, f"Updated contact {contact.name}.")
    return redirect("trusted_contacts")


@login_required
@require_POST
def set_primary_contact(request, contact_id):
    contact = get_object_or_404(TrustedContact, id=contact_id, user=request.user)
    TrustedContact.objects.filter(user=request.user).update(is_primary=False)
    contact.is_primary = True
    contact.save(update_fields=["is_primary"])
    messages.success(request, f"{contact.name} is now your primary emergency contact.")
    return redirect("trusted_contacts")


@login_required
@require_POST
def delete_contact(request, contact_id):
    contact = get_object_or_404(TrustedContact, id=contact_id, user=request.user)
    name = contact.name
    was_primary = contact.is_primary
    contact.delete()

    if was_primary:
        next_contact = TrustedContact.objects.filter(user=request.user).order_by("created_at").first()
        if next_contact:
            next_contact.is_primary = True
            next_contact.save(update_fields=["is_primary"])

    messages.success(request, f"Removed {name} from your trusted contacts.")
    return redirect("trusted_contacts")


@login_required
def emergency_contacts_data(request):
    contacts = TrustedContact.objects.filter(user=request.user).order_by("-is_primary", "name")
    return JsonResponse({
        "success": True,
        "contacts": [contact.to_dict() for contact in contacts],
    })


def create_sos_alert(request):
    """
    Web SOS endpoint (POST + CSRF + authenticated user required).
    Unauthenticated callers receive 401 with direct emergency dial info (112/181)
    and NO database SOSAlert is created.
    """
    if request.method != "POST":
        return JsonResponse(
            {"success": False, "message": "Only POST requests are allowed."},
            status=405,
        )

    if not request.user.is_authenticated:
        return JsonResponse(
            {
                "success": False,
                "code": "authentication_required",
                "message": "Please sign in to log an SOS alert. For immediate help, dial 112 or 181 directly.",
                "tel_url": "tel:112",
                "emergency_numbers": ["112", "181", "100"],
            },
            status=401,
        )

    payload, error, status_code = create_or_dedup_sos(
        user=request.user,
        contact_id=request.POST.get("contact_id"),
        lat_raw=request.POST.get("latitude"),
        lng_raw=request.POST.get("longitude"),
        accuracy_raw=request.POST.get("accuracy"),
        client_request_id=request.POST.get("client_request_id"),
    )
    if error:
        return JsonResponse({"success": False, "message": error}, status=status_code)
    return JsonResponse(payload, status=status_code)
