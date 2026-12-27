"""Lightweight, configurable CORS middleware for SheSafe API endpoints."""

from django.conf import settings
from django.http import HttpResponse


class CORSMiddleware:
    """
    Adds CORS headers to /api/ (and /accounts/) responses for allowed origins.
    Configured via settings.CORS_ALLOWED_ORIGINS and settings.CORS_ALLOW_ALL_ORIGINS.
    """

    ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    ALLOWED_HEADERS = "Authorization, Content-Type, X-CSRFToken, X-Requested-With, Accept"

    def __init__(self, get_response):
        self.get_response = get_response

    def _is_api_path(self, path: str) -> bool:
        return path.startswith("/api/") or path.startswith("/accounts/")

    def _allowed_origin(self, origin: str):
        """
        Return (origin_header_value, allow_credentials).
        Never allow credentialed cross-origin requests when matching via wildcard/allow-all.
        """
        if not origin:
            return None, False
        allowed = getattr(settings, "CORS_ALLOWED_ORIGINS", [])
        if origin in allowed:
            return origin, True
        if getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False):
            return "*", False
        return None, False

    def __call__(self, request):
        origin = request.headers.get("Origin", "")
        is_api = self._is_api_path(request.path)

        if is_api and request.method == "OPTIONS":
            response = HttpResponse(status=204)
            allowed_origin, allow_creds = self._allowed_origin(origin)
            if allowed_origin:
                response["Access-Control-Allow-Origin"] = allowed_origin
                response["Access-Control-Allow-Methods"] = self.ALLOWED_METHODS
                response["Access-Control-Allow-Headers"] = self.ALLOWED_HEADERS
                if allow_creds:
                    response["Access-Control-Allow-Credentials"] = "true"
                response["Access-Control-Max-Age"] = "86400"
                response["Vary"] = "Origin"
            return response

        response = self.get_response(request)

        if is_api and origin:
            allowed_origin, allow_creds = self._allowed_origin(origin)
            if allowed_origin:
                response["Access-Control-Allow-Origin"] = allowed_origin
                response["Access-Control-Allow-Methods"] = self.ALLOWED_METHODS
                response["Access-Control-Allow-Headers"] = self.ALLOWED_HEADERS
                if allow_creds:
                    response["Access-Control-Allow-Credentials"] = "true"
                response["Vary"] = "Origin"

        return response
