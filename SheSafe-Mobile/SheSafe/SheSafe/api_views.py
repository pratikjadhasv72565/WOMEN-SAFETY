"""
Unified RESTful JSON API for SheSafe mobile (React Native / Expo) and web clients.

Authentication:
  - Mobile clients send `Authorization: Bearer <token>` obtained from /api/auth/login/
    or /api/auth/register/.
  - Tokens are opaque 256-bit random strings; only their SHA-256 hash is stored in DB.
  - Web same-origin clients may also use session cookies where appropriate.
"""

import mimetypes
import os

from django.contrib.auth import authenticate, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from contacts.models import SOSAlert, TrustedContact
from contacts.views import VALID_RELATIONSHIPS, create_or_dedup_sos
from reports.models import SafetyReport
from reports.views import create_report_for_user
from safety.models import AuthToken, SafetyCheckIn, UserProfile
from safety.views import create_checkin_for_user
from .auth_utils import api_auth_required, authenticate_api_request, parse_json_body
from .validators import (
    ALLOWED_EVIDENCE_EXTENSIONS,
    MAX_CONTACT_NAME_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_EVIDENCE_SIZE_BYTES,
    validate_email_value,
    validate_password_strength,
    validate_phone_number,
    validate_username_value,
)


EMERGENCY_HELPLINES = [
    {
        "number": "112",
        "name": "National Emergency",
        "description": "Unified emergency response for police, ambulance, fire & disaster relief.",
        "category": "all-in-one",
    },
    {
        "number": "181",
        "name": "Women Helpline",
        "description": "24/7 dedicated helpline for women facing harassment, violence, or distress.",
        "category": "women",
    },
    {
        "number": "100",
        "name": "Police Emergency",
        "description": "Direct contact with the local police control room.",
        "category": "police",
    },
    {
        "number": "1091",
        "name": "Women Police Helpline",
        "description": "Direct police assistance dedicated to women in distress.",
        "category": "women",
    },
    {
        "number": "1098",
        "name": "Childline India",
        "description": "24/7 emergency helpline for children in need of care and protection.",
        "category": "support",
    },
]

CHECKIN_DURATION_OPTIONS = [
    {"minutes": 15, "label": "15 Minutes"},
    {"minutes": 30, "label": "30 Minutes"},
    {"minutes": 60, "label": "1 Hour"},
    {"minutes": 120, "label": "2 Hours"},
    {"minutes": 240, "label": "4 Hours"},
]


def _serialize_user(user: User):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "phone": profile.phone_number,
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
    }


def _choices_list(choices):
    return [{"value": code, "label": label} for code, label in choices]


def _no_store(response):
    """Prevent browsers and intermediaries from caching sensitive API responses."""
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return response


# ---------------------------------------------------------------------------
# Health & Config (Public)
# ---------------------------------------------------------------------------

def api_health(request):
    return JsonResponse({
        "success": True,
        "status": "ok",
        "service": "Nari Suraksha & Sahayata Portal API",
        "version": "5.0",
        "server_time": timezone.now().isoformat(),
    })


def api_config(request):
    """Returns canonical choice lists synchronized between backend, web, and mobile."""
    return JsonResponse({
        "success": True,
        "relationship_choices": _choices_list(TrustedContact.RELATIONSHIP_CHOICES),
        "report_types": _choices_list(SafetyReport.REPORT_TYPES),
        "report_statuses": _choices_list(SafetyReport.STATUS_CHOICES),
        "checkin_statuses": _choices_list(SafetyCheckIn.STATUS_CHOICES),
        "checkin_durations": CHECKIN_DURATION_OPTIONS,
        "helplines": EMERGENCY_HELPLINES,
        "evidence_rules": {
            "allowed_extensions": sorted(ALLOWED_EVIDENCE_EXTENSIONS),
            "max_size_bytes": MAX_EVIDENCE_SIZE_BYTES,
            "max_size_mb": MAX_EVIDENCE_SIZE_BYTES // (1024 * 1024),
        },
        "max_description_length": MAX_DESCRIPTION_LENGTH,
        "server_time": timezone.now().isoformat(),
    })


# ---------------------------------------------------------------------------
# Authentication (Token-based for mobile + optional session compatibility)
# ---------------------------------------------------------------------------

@csrf_exempt
def api_auth_login(request):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    data, parse_err = parse_json_body(request)
    if parse_err:
        return JsonResponse({"success": False, "message": parse_err}, status=400)

    login_input = str(data.get("username") or data.get("email") or "").strip()
    password = str(data.get("password") or "")
    device_name = str(data.get("device_name") or "Nari Suraksha & Sahayata Portal Mobile").strip()

    if not login_input or not password:
        return JsonResponse(
            {"success": False, "message": "Username/email and password are required."},
            status=400,
        )

    user = authenticate(request, username=login_input, password=password)
    if user is None and "@" in login_input:
        user_obj = User.objects.filter(email__iexact=login_input).first()
        if user_obj:
            user = authenticate(request, username=user_obj.username, password=password)

    if user is None:
        return JsonResponse(
            {"success": False, "message": "Invalid username/email or password."},
            status=401,
        )

    if not user.is_active:
        return JsonResponse(
            {"success": False, "message": "This account has been disabled."},
            status=403,
        )

    raw_token, token_obj = AuthToken.issue(user, device_name=device_name)

    return _no_store(JsonResponse({
        "success": True,
        "token": raw_token,
        "token_expires_at": token_obj.expires_at.isoformat(),
        "user": _serialize_user(user),
        # Top-level compatibility keys for legacy clients
        "username": user.username,
        "email": user.email,
    }))


@csrf_exempt
def api_auth_register(request):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    data, parse_err = parse_json_body(request)
    if parse_err:
        return JsonResponse({"success": False, "message": parse_err}, status=400)

    username = str(data.get("username") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    phone = str(data.get("phone") or "").strip()
    password = str(data.get("password") or "")
    confirm_password = str(data.get("confirm_password") or "")
    device_name = str(data.get("device_name") or "Nari Suraksha & Sahayata Portal Mobile").strip()

    ok, username_clean, err = validate_username_value(username)
    if not ok:
        return JsonResponse({"success": False, "message": err}, status=400)
    if User.objects.filter(username__iexact=username_clean).exists():
        return JsonResponse(
            {"success": False, "message": f"Username '{username_clean}' is already taken."},
            status=409,
        )

    ok, email_clean, err = validate_email_value(email)
    if not ok:
        return JsonResponse({"success": False, "message": err}, status=400)
    if User.objects.filter(email__iexact=email_clean).exists():
        return JsonResponse(
            {"success": False, "message": "An account with this email already exists."},
            status=409,
        )

    ok, phone_clean, err = validate_phone_number(phone)
    if not ok:
        return JsonResponse({"success": False, "message": err}, status=400)

    ok, err = validate_password_strength(password, confirm_password, username_clean, email_clean)
    if not ok:
        return JsonResponse({"success": False, "message": err}, status=400)

    temp_user = User(username=username_clean, email=email_clean)
    try:
        validate_password(password, user=temp_user)
    except ValidationError as exc:
        msg = exc.messages[0] if exc.messages else "Password does not meet security requirements."
        return JsonResponse({"success": False, "message": msg}, status=400)

    try:
        user = User.objects.create_user(
            username=username_clean,
            email=email_clean,
            password=password,
        )
        UserProfile.objects.create(user=user, phone_number=phone_clean)
    except IntegrityError:
        return JsonResponse(
            {"success": False, "message": "An account with this username or email already exists."},
            status=409,
        )

    issue_token = data.get("issue_token", True)
    if isinstance(issue_token, str):
        issue_token = issue_token.strip().lower() not in {"false", "0", "no"}
    else:
        issue_token = bool(issue_token)

    payload = {
        "success": True,
        "user": _serialize_user(user),
        "username": user.username,
        "email": user.email,
    }
    if issue_token:
        raw_token, token_obj = AuthToken.issue(user, device_name=device_name)
        payload["token"] = raw_token
        payload["token_expires_at"] = token_obj.expires_at.isoformat()
    else:
        payload["message"] = "Account created successfully. Please sign in."

    return _no_store(JsonResponse(payload, status=201))


@csrf_exempt
def api_auth_logout(request):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    user = authenticate_api_request(request)
    revoked = False
    if getattr(request, "auth_token", None) is not None:
        request.auth_token.delete()
        revoked = True
    if request.user.is_authenticated:
        logout(request)

    return _no_store(JsonResponse({
        "success": True,
        "token_revoked": revoked,
        "message": "Logged out successfully." if (user or revoked) else "No active session found.",
    }))


@api_auth_required
def api_auth_me(request):
    return _no_store(JsonResponse({
        "success": True,
        "user": _serialize_user(request.user),
        "token_expires_at": (
            request.auth_token.expires_at.isoformat() if request.auth_token else None
        ),
        "server_time": timezone.now().isoformat(),
    }))


# ---------------------------------------------------------------------------
# Dashboard Summary
# ---------------------------------------------------------------------------

@api_auth_required
def api_dashboard(request):
    if request.method != "GET":
        return JsonResponse({"success": False, "message": "GET method required."}, status=405)

    SafetyCheckIn.expire_overdue(user=request.user)

    contacts_qs = TrustedContact.objects.filter(user=request.user).order_by("-is_primary", "name")
    primary_contact = contacts_qs.filter(is_primary=True).first() or contacts_qs.first()
    active_checkin = (
        SafetyCheckIn.objects.filter(user=request.user, is_active=True, status="active")
        .order_by("-started_at")
        .first()
    )
    active_sos = (
        SOSAlert.objects.filter(user=request.user, is_active=True, status="active")
        .order_by("-created_at")
        .first()
    )

    return JsonResponse({
        "success": True,
        "user": _serialize_user(request.user),
        "primary_contact": primary_contact.to_dict() if primary_contact else None,
        "contacts_count": contacts_qs.count(),
        "active_checkin": active_checkin.to_dict() if active_checkin else None,
        "active_sos": active_sos.to_dict() if active_sos else None,
        "sos_count": SOSAlert.objects.filter(user=request.user).count(),
        "reports_count": SafetyReport.objects.filter(user=request.user).count(),
        "helplines": EMERGENCY_HELPLINES,
        "server_time": timezone.now().isoformat(),
    })


# ---------------------------------------------------------------------------
# Trusted Contacts CRUD
# ---------------------------------------------------------------------------

@csrf_exempt
@api_auth_required
def api_contacts(request):
    if request.method == "GET":
        contacts = TrustedContact.objects.filter(user=request.user).order_by("-is_primary", "name")
        return JsonResponse({
            "success": True,
            "contacts": [c.to_dict() for c in contacts],
            "relationship_choices": _choices_list(TrustedContact.RELATIONSHIP_CHOICES),
        })

    if request.method == "POST":
        data, parse_err = parse_json_body(request)
        if parse_err:
            return JsonResponse({"success": False, "message": parse_err}, status=400)

        name = str(data.get("name") or "").strip()
        phone = str(data.get("phone") or "").strip()
        relationship = str(data.get("relationship") or "").strip().lower()
        is_primary = bool(data.get("is_primary") in [True, "true", "True", "1", 1, "on"])

        if not name:
            return JsonResponse({"success": False, "message": "Contact name is required."}, status=400)
        if len(name) > MAX_CONTACT_NAME_LENGTH:
            return JsonResponse(
                {"success": False, "message": f"Name must be {MAX_CONTACT_NAME_LENGTH} characters or fewer."},
                status=400,
            )

        ok, normalized_phone, phone_err = validate_phone_number(phone)
        if not ok:
            return JsonResponse({"success": False, "message": phone_err}, status=400)

        if relationship not in VALID_RELATIONSHIPS:
            return JsonResponse(
                {"success": False, "message": "Please select a valid relationship."},
                status=400,
            )

        if not TrustedContact.objects.filter(user=request.user).exists():
            is_primary = True

        if is_primary:
            TrustedContact.objects.filter(user=request.user).update(is_primary=False)

        contact = TrustedContact.objects.create(
            user=request.user,
            name=name,
            phone=normalized_phone,
            relationship=relationship,
            is_primary=is_primary,
        )
        return JsonResponse(
            {"success": True, "contact": contact.to_dict(), "message": "Trusted contact added."},
            status=201,
        )

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@csrf_exempt
@api_auth_required
def api_contact_detail(request, contact_id):
    contact = TrustedContact.objects.filter(id=contact_id, user=request.user).first()
    if contact is None:
        return JsonResponse({"success": False, "message": "Contact not found."}, status=404)

    if request.method == "GET":
        return JsonResponse({"success": True, "contact": contact.to_dict()})

    if request.method in {"PUT", "PATCH"}:
        data, parse_err = parse_json_body(request)
        if parse_err:
            return JsonResponse({"success": False, "message": parse_err}, status=400)

        if "name" in data:
            name = str(data.get("name") or "").strip()
            if not name or len(name) > MAX_CONTACT_NAME_LENGTH:
                return JsonResponse({"success": False, "message": "Please provide a valid contact name."}, status=400)
            contact.name = name

        if "phone" in data:
            ok, normalized_phone, phone_err = validate_phone_number(str(data.get("phone") or ""))
            if not ok:
                return JsonResponse({"success": False, "message": phone_err}, status=400)
            contact.phone = normalized_phone

        if "relationship" in data:
            relationship = str(data.get("relationship") or "").strip().lower()
            if relationship not in VALID_RELATIONSHIPS:
                return JsonResponse({"success": False, "message": "Please select a valid relationship."}, status=400)
            contact.relationship = relationship

        if "is_primary" in data:
            make_primary = data.get("is_primary") in [True, "true", "True", "1", 1, "on"]
            if make_primary:
                TrustedContact.objects.filter(user=request.user).exclude(pk=contact.pk).update(is_primary=False)
                contact.is_primary = True
            elif contact.is_primary:
                # Only allow unsetting if another contact exists to promote
                other = TrustedContact.objects.filter(user=request.user).exclude(pk=contact.pk).first()
                if other:
                    contact.is_primary = False
                    other.is_primary = True
                    other.save(update_fields=["is_primary"])

        contact.save()
        return JsonResponse({"success": True, "contact": contact.to_dict(), "message": "Contact updated."})

    if request.method == "DELETE":
        was_primary = contact.is_primary
        contact.delete()
        if was_primary:
            next_contact = TrustedContact.objects.filter(user=request.user).order_by("created_at").first()
            if next_contact:
                next_contact.is_primary = True
                next_contact.save(update_fields=["is_primary"])
        return JsonResponse({"success": True, "message": "Contact deleted."})

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@csrf_exempt
@api_auth_required
def api_contact_set_primary(request, contact_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    contact = TrustedContact.objects.filter(id=contact_id, user=request.user).first()
    if contact is None:
        return JsonResponse({"success": False, "message": "Contact not found."}, status=404)

    TrustedContact.objects.filter(user=request.user).update(is_primary=False)
    contact.is_primary = True
    contact.save(update_fields=["is_primary"])
    return JsonResponse({
        "success": True,
        "contact": contact.to_dict(),
        "message": f"{contact.name} is now your primary emergency contact.",
    })


# ---------------------------------------------------------------------------
# Emergency SOS Alerts
# ---------------------------------------------------------------------------

@csrf_exempt
@api_auth_required
def api_sos(request):
    if request.method == "GET":
        alerts = SOSAlert.objects.filter(user=request.user).order_by("-created_at")[:25]
        return JsonResponse({
            "success": True,
            "alerts": [a.to_dict() for a in alerts],
        })

    if request.method == "POST":
        data, parse_err = parse_json_body(request)
        if parse_err:
            return JsonResponse({"success": False, "message": parse_err}, status=400)

        accuracy_raw = (
            data.get("accuracy")
            if data.get("accuracy") is not None
            else data.get("accuracy_meters")
        )
        payload, error, status_code = create_or_dedup_sos(
            user=request.user,
            contact_id=data.get("contact_id"),
            lat_raw=data.get("latitude"),
            lng_raw=data.get("longitude"),
            accuracy_raw=accuracy_raw,
            client_request_id=data.get("client_request_id"),
        )
        if error:
            return JsonResponse({"success": False, "message": error}, status=status_code)
        return _no_store(JsonResponse(payload, status=status_code))

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@csrf_exempt
@api_auth_required
def api_sos_status(request, alert_id, new_status):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    alert = SOSAlert.objects.filter(id=alert_id, user=request.user).first()
    if alert is None:
        return JsonResponse({"success": False, "message": "SOS alert not found."}, status=404)

    if alert.status != "active":
        return JsonResponse({
            "success": True,
            "alert": alert.to_dict(),
            "message": f"SOS alert is already {alert.status}.",
        })

    alert.status = new_status
    alert.is_active = False
    alert.resolved_at = timezone.now()
    alert.save(update_fields=["status", "is_active", "resolved_at"])
    return JsonResponse({
        "success": True,
        "alert": alert.to_dict(),
        "message": f"SOS alert marked as {new_status}.",
    })


# ---------------------------------------------------------------------------
# Safety Check-Ins
# ---------------------------------------------------------------------------

@csrf_exempt
@api_auth_required
def api_checkins(request):
    SafetyCheckIn.expire_overdue(user=request.user)

    if request.method == "GET":
        active = (
            SafetyCheckIn.objects.filter(user=request.user, is_active=True, status="active")
            .order_by("-started_at")
            .first()
        )
        history = SafetyCheckIn.objects.filter(user=request.user).order_by("-started_at")[:20]
        return JsonResponse({
            "success": True,
            "active_checkin": active.to_dict() if active else None,
            "history": [c.to_dict() for c in history],
            "server_time": timezone.now().isoformat(),
            "auto_alert_notice": (
                "Check-in expiry is tracked on the server and device. "
                "Automatic SMS/call alerts to contacts are NOT configured on this server."
            ),
        })

    if request.method == "POST":
        data, parse_err = parse_json_body(request)
        if parse_err:
            return JsonResponse({"success": False, "message": parse_err}, status=400)

        checkin_obj, error, status_code = create_checkin_for_user(
            user=request.user,
            trusted_contact_name=str(data.get("trusted_contact") or ""),
            duration_raw=data.get("duration_minutes") if "duration_minutes" in data else data.get("duration"),
            message_text=str(data.get("message") or ""),
            contact_id=data.get("contact_id"),
        )
        if error:
            return JsonResponse({"success": False, "message": error}, status=status_code)
        return JsonResponse(
            {
                "success": True,
                "checkin": checkin_obj.to_dict(),
                "message": "Safety check-in started.",
                "auto_alert_notice": (
                    "Timer is tracked securely. Missed check-ins do NOT automatically "
                    "contact emergency services unless an external SMS/alert service is configured."
                ),
            },
            status=status_code,
        )

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@api_auth_required
def api_checkin_detail(request, checkin_id):
    if request.method != "GET":
        return JsonResponse({"success": False, "message": "GET method required."}, status=405)

    SafetyCheckIn.expire_overdue(user=request.user)
    checkin_obj = SafetyCheckIn.objects.filter(id=checkin_id, user=request.user).first()
    if checkin_obj is None:
        return JsonResponse({"success": False, "message": "Check-in not found."}, status=404)

    return JsonResponse({
        "success": True,
        "checkin": checkin_obj.to_dict(),
        "server_time": timezone.now().isoformat(),
    })


@csrf_exempt
@api_auth_required
def api_checkin_transition(request, checkin_id, new_status):
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    SafetyCheckIn.expire_overdue(user=request.user)
    checkin_obj = SafetyCheckIn.objects.filter(id=checkin_id, user=request.user).first()
    if checkin_obj is None:
        return JsonResponse({"success": False, "message": "Check-in not found."}, status=404)

    if not checkin_obj.is_active or checkin_obj.status != "active":
        return JsonResponse({
            "success": True,
            "checkin": checkin_obj.to_dict(),
            "message": f"Check-in is already {checkin_obj.status}.",
        })

    checkin_obj.is_active = False
    checkin_obj.status = new_status
    checkin_obj.completed_at = timezone.now()
    checkin_obj.save(update_fields=["is_active", "status", "completed_at"])

    msg = "Check-in marked safe and completed." if new_status == "completed" else "Check-in cancelled."
    return JsonResponse({
        "success": True,
        "checkin": checkin_obj.to_dict(),
        "message": msg,
    })


# ---------------------------------------------------------------------------
# Safety / Incident Reports
# ---------------------------------------------------------------------------

@csrf_exempt
@api_auth_required
def api_reports(request):
    if request.method == "GET":
        reports = SafetyReport.objects.filter(user=request.user).order_by("-created_at")
        return JsonResponse({
            "success": True,
            "reports": [r.to_dict() for r in reports],
            "report_types": _choices_list(SafetyReport.REPORT_TYPES),
        })

    if request.method == "POST":
        content_type = (request.content_type or "").lower()
        if "multipart/form-data" in content_type:
            data = request.POST
            evidence_file = request.FILES.get("evidence")
        else:
            data, parse_err = parse_json_body(request)
            if parse_err:
                return JsonResponse({"success": False, "message": parse_err}, status=400)
            evidence_file = None

        report, error, status_code = create_report_for_user(
            user=request.user,
            report_type=str(data.get("report_type") or ""),
            incident_date_str=str(data.get("incident_date") or ""),
            incident_time_str=str(data.get("incident_time") or ""),
            location=str(data.get("location") or ""),
            description=str(data.get("description") or ""),
            evidence_file=evidence_file,
        )
        if error:
            return JsonResponse({"success": False, "message": error}, status=status_code)

        return JsonResponse(
            {
                "success": True,
                "report": report.to_dict(),
                "message": "Safety report submitted successfully.",
            },
            status=status_code,
        )

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@csrf_exempt
@api_auth_required
def api_report_detail(request, report_id):
    report = SafetyReport.objects.filter(id=report_id, user=request.user).first()
    if report is None:
        return JsonResponse({"success": False, "message": "Report not found."}, status=404)

    if request.method == "GET":
        return JsonResponse({"success": True, "report": report.to_dict()})

    if request.method == "DELETE":
        if report.evidence:
            try:
                report.evidence.delete(save=False)
            except Exception:
                pass
        report.delete()
        return JsonResponse({"success": True, "message": "Report deleted."})

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@api_auth_required
def api_report_evidence(request, report_id):
    if request.method != "GET":
        return JsonResponse({"success": False, "message": "GET method required."}, status=405)

    report = SafetyReport.objects.filter(id=report_id, user=request.user).first()
    if report is None:
        return JsonResponse({"success": False, "message": "Report not found."}, status=404)
    if not report.evidence:
        return JsonResponse({"success": False, "message": "No evidence file attached."}, status=404)

    try:
        file_handle = report.evidence.open("rb")
    except FileNotFoundError:
        return JsonResponse({"success": False, "message": "Evidence file not found in storage."}, status=404)

    filename = report.evidence_original_name or os.path.basename(report.evidence.name)
    content_type, _ = mimetypes.guess_type(filename)
    response = FileResponse(
        file_handle,
        content_type=content_type or "application/octet-stream",
        as_attachment=True,
        filename=filename,
    )
    response["X-Content-Type-Options"] = "nosniff"
    return _no_store(response)
