"""Authentication helpers and decorators for SheSafe JSON REST APIs."""

import json
from functools import wraps
from django.http import JsonResponse


def parse_json_body(request):
    """
    Safely parse JSON body if present.
    Returns (data_dict, error_message).
    """
    content_type = (request.content_type or "").lower()
    if "application/json" in content_type:
        if not request.body:
            return {}, None
        try:
            parsed = json.loads(request.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None, "Invalid JSON payload."
        if not isinstance(parsed, dict):
            return None, "JSON payload must be an object."
        return parsed, None

    if request.body and not request.POST:
        try:
            parsed = json.loads(request.body.decode("utf-8"))
            if isinstance(parsed, dict):
                return parsed, None
        except (ValueError, UnicodeDecodeError):
            pass

    return request.POST.dict(), None


def extract_bearer_token(request):
    """Extract Bearer token from Authorization header, if present."""
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header:
        return None
    parts = auth_header.split(None, 1)
    if len(parts) == 2 and parts[0].lower() in {"bearer", "token"}:
        return parts[1].strip()
    return None


def authenticate_api_request(request):
    """
    Authenticate an API request using:
      1. Authorization: Bearer <token> (SHA-256 hashed AuthToken in DB)
      2. Active Django session (for same-origin web AJAX requests)
    Sets request.auth_token when authenticated via token.
    Returns User or None.
    """
    from safety.models import AuthToken

    request.auth_token = None
    raw_token = extract_bearer_token(request)

    if raw_token:
        user, token_obj = AuthToken.authenticate(raw_token)
        if user is not None:
            request.user = user
            request.auth_token = token_obj
            return user
        return None

    if hasattr(request, "user") and request.user.is_authenticated:
        return request.user

    return None


def api_auth_required(view_func):
    """Decorator enforcing token or session authentication on JSON API views."""
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        user = authenticate_api_request(request)
        if user is None:
            return JsonResponse(
                {
                    "success": False,
                    "code": "authentication_required",
                    "message": "Authentication required. Please log in again.",
                },
                status=401,
            )
        return view_func(request, *args, **kwargs)

    return wrapped
