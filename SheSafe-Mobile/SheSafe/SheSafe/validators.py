"""Shared validation and normalization helpers for SheSafe backend."""

import os
import re
from datetime import date, time, timedelta
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.utils import timezone


# Allowed evidence upload types and maximum file size (5 MB)
ALLOWED_EVIDENCE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf", ".txt"}
ALLOWED_EVIDENCE_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "application/pdf",
    "text/plain",
}
MAX_EVIDENCE_SIZE_BYTES = 5 * 1024 * 1024

# Safety check-in bounds (minutes)
MIN_CHECKIN_MINUTES = 5
MAX_CHECKIN_MINUTES = 24 * 60  # 24 hours
VALID_CHECKIN_DURATIONS = {15, 30, 60, 120, 240, 480}

# SOS deduplication window (seconds)
SOS_DEDUP_WINDOW_SECONDS = 30

# Max lengths
MAX_DESCRIPTION_LENGTH = 1000
MAX_LOCATION_LENGTH = 255
MAX_CONTACT_NAME_LENGTH = 100
MAX_CHECKIN_MESSAGE_LENGTH = 500


def normalize_phone(phone: str) -> str:
    """Strip whitespace and common punctuation, preserving a leading '+'."""
    if not phone:
        return ""
    stripped = str(phone).strip()
    has_plus = stripped.startswith("+")
    digits = re.sub(r"\D", "", stripped)
    return f"+{digits}" if has_plus and digits else digits


def validate_phone_number(phone: str, allow_short_emergency: bool = False):
    """
    Validate a phone number string.
    Returns (is_valid, normalized_phone, error_message).
    """
    raw = (phone or "").strip()
    if not raw:
        return False, "", "Phone number is required."

    # Reject unexpected letters/symbols
    if re.search(r"[^\d\s\-\(\)\+]", raw):
        return False, "", "Phone number can only contain digits, spaces, +, -, and parentheses."

    # Plus sign only allowed at start
    if "+" in raw[1:]:
        return False, "", "The '+' sign is only allowed at the beginning of the phone number."

    cleaned = normalize_phone(raw)
    digits_only = cleaned.lstrip("+")

    if allow_short_emergency and digits_only in {"100", "101", "102", "108", "1091", "1098", "112", "181"}:
        return True, digits_only, None

    if not re.match(r"^[0-9]{10,15}$", digits_only):
        return (
            False,
            "",
            "Please enter a valid mobile number (10 to 15 digits, e.g. 9876543210 or +919876543210).",
        )

    return True, cleaned, None


def validate_username_value(username: str):
    """Validate username format and length."""
    value = (username or "").strip()
    if not value:
        return False, "", "Username is required."
    if len(value) < 3 or len(value) > 30:
        return False, "", "Username must be between 3 and 30 characters long."
    if not re.match(r"^[a-zA-Z0-9_]+$", value):
        return (
            False,
            "",
            "Username can only contain letters, numbers, and underscores (no spaces or special symbols).",
        )
    if not re.search(r"[a-zA-Z]", value):
        return False, "", "Username must contain at least one letter."
    return True, value, None


def validate_email_value(email: str):
    """Validate and normalize email address."""
    value = (email or "").strip().lower()
    if not value:
        return False, "", "Email address is required."
    try:
        django_validate_email(value)
    except ValidationError:
        return False, "", "Please enter a valid email address (e.g. name@example.com)."
    return True, value, None


def validate_password_strength(password: str, confirm_password: str, username: str = "", email: str = ""):
    """Validate password complexity consistently across web and mobile registration."""
    if not password:
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter (A-Z)."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter (a-z)."
    if not re.search(r"[0-9]", password):
        return False, "Password must contain at least one number (0-9)."
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>_\-+=]", password):
        return False, "Password must contain at least one special character (!@#$%^&* etc.)."
    if username and password.lower() == username.lower():
        return False, "Password cannot be identical to your username."
    if email:
        email_local = email.split("@")[0].lower()
        if password.lower() == email.lower() or (len(email_local) >= 4 and email_local in password.lower()):
            return False, "Password cannot contain your email address."
    if password != confirm_password:
        return False, "Passwords do not match. Please re-enter your password correctly."
    return True, None


def validate_coordinates(lat_raw, lng_raw, accuracy_raw=None):
    """
    Validate optional latitude/longitude pair and accuracy.
    Returns (has_valid_coords, lat, lng, accuracy, error_message).
    """
    has_lat = lat_raw is not None and str(lat_raw).strip() != ""
    has_lng = lng_raw is not None and str(lng_raw).strip() != ""

    if not has_lat and not has_lng:
        return False, None, None, None, None

    if has_lat != has_lng:
        return False, None, None, None, "Both latitude and longitude must be provided together."

    try:
        lat = float(lat_raw)
        lng = float(lng_raw)
    except (ValueError, TypeError):
        return False, None, None, None, "Coordinates must be valid numbers."

    # Guard against NaN / Infinity
    if lat != lat or lng != lng or abs(lat) == float("inf") or abs(lng) == float("inf"):
        return False, None, None, None, "Coordinates must be finite numbers."

    if not (-90.0 <= lat <= 90.0):
        return False, None, None, None, "Latitude must be between -90 and 90."
    if not (-180.0 <= lng <= 180.0):
        return False, None, None, None, "Longitude must be between -180 and 180."

    accuracy = None
    if accuracy_raw is not None and str(accuracy_raw).strip() != "":
        try:
            acc = float(accuracy_raw)
            if acc == acc and acc >= 0 and acc < 100000:
                accuracy = round(acc, 2)
        except (ValueError, TypeError):
            accuracy = None

    return True, round(lat, 7), round(lng, 7), accuracy, None


def _read_file_header(uploaded_file, num_bytes: int = 32) -> bytes:
    """Safely peek the first bytes of an uploaded file without losing stream position."""
    pos = None
    try:
        pos = uploaded_file.tell()
    except (AttributeError, OSError):
        pos = None
    try:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
        header = uploaded_file.read(num_bytes) or b""
    except OSError:
        header = b""
    finally:
        if pos is not None and hasattr(uploaded_file, "seek"):
            try:
                uploaded_file.seek(pos)
            except OSError:
                pass
    return header


def validate_evidence_file(uploaded_file):
    """
    Validate an uploaded evidence file's size, extension, MIME type, and file header signature.
    Returns (is_valid, error_message).
    """
    if uploaded_file is None:
        return True, None

    if uploaded_file.size == 0:
        return False, "The uploaded file is empty."

    if uploaded_file.size > MAX_EVIDENCE_SIZE_BYTES:
        mb = MAX_EVIDENCE_SIZE_BYTES // (1024 * 1024)
        return False, f"Evidence file is too large. Maximum allowed size is {mb} MB."

    filename = uploaded_file.name or ""
    _, ext = os.path.splitext(filename)
    ext = ext.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        allowed_list = ", ".join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))
        return False, f"Unsupported file type '{ext or 'unknown'}'. Allowed types: {allowed_list}."

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_EVIDENCE_CONTENT_TYPES and content_type != "application/octet-stream":
        return False, f"Unsupported file content type '{content_type}'."

    # Verify basic magic bytes to block renamed executables or script payloads
    header = _read_file_header(uploaded_file, 32)
    if ext in {".jpg", ".jpeg"}:
        if not header.startswith(b"\xff\xd8\xff"):
            return False, "Uploaded file content does not match a valid JPEG image."
    elif ext == ".png":
        if not header.startswith(b"\x89PNG\r\n\x1a\n"):
            return False, "Uploaded file content does not match a valid PNG image."
    elif ext == ".webp":
        if not (len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"):
            return False, "Uploaded file content does not match a valid WEBP image."
    elif ext == ".pdf":
        if not header.startswith(b"%PDF-"):
            return False, "Uploaded file content does not match a valid PDF document."
    elif ext == ".txt":
        if b"\x00" in header:
            return False, "Uploaded text file contains invalid binary data."

    return True, None


def validate_incident_datetime(date_str: str, time_str: str):
    """
    Parse and validate incident date and time.
    Rejects invalid formats and dates more than 1 day in the future (timezone slack).
    Returns (is_valid, parsed_date, parsed_time, error_message).
    """
    if not (date_str or "").strip():
        return False, None, None, "Incident date is required."
    if not (time_str or "").strip():
        return False, None, None, "Incident time is required."

    try:
        parsed_date = date.fromisoformat(str(date_str).strip())
    except ValueError:
        return False, None, None, "Invalid incident date format. Use YYYY-MM-DD."

    time_clean = str(time_str).strip()
    if len(time_clean) > 8:
        time_clean = time_clean[:8]
    try:
        parsed_time = time.fromisoformat(time_clean)
    except ValueError:
        return False, None, None, "Invalid incident time format. Use HH:MM."

    today = timezone.localdate()
    if parsed_date > today + timedelta(days=1):
        return False, None, None, "Incident date cannot be in the future."
    if parsed_date.year < 2000:
        return False, None, None, "Incident date must be in or after the year 2000."

    return True, parsed_date, parsed_time, None
