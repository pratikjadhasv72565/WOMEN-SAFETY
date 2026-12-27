from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from safety.models import UserProfile
from .validators import (
    validate_email_value,
    validate_password_strength,
    validate_phone_number,
    validate_username_value,
)


def home(request):
    return render(request, "index.html")


def _safe_next_url(request, raw_next: str) -> str:
    if raw_next and url_has_allowed_host_and_scheme(
        url=raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw_next
    return "/"


def _authenticate_by_username_or_email(request, login_input: str, password: str):
    """Authenticate user by username or case-insensitive email."""
    user = authenticate(request, username=login_input, password=password)
    if user is None and "@" in login_input:
        user_obj = User.objects.filter(email__iexact=login_input).first()
        if user_obj:
            user = authenticate(request, username=user_obj.username, password=password)
    return user


def login_page(request):
    if request.user.is_authenticated:
        return redirect("home")

    next_url = request.GET.get("next") or request.POST.get("next") or "/"
    safe_next = _safe_next_url(request, next_url)

    if request.method == "POST":
        login_input = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")

        user = _authenticate_by_username_or_email(request, login_input, password)
        if user is not None:
            login(request, user)
            return redirect(safe_next)

        return render(
            request,
            "login.html",
            {
                "error": "Invalid username/email or password.",
                "login_input": login_input,
                "next_url": safe_next,
            },
        )

    return render(request, "login.html", {"next_url": safe_next})


def register_page(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        error = None

        ok, username_clean, err = validate_username_value(username)
        if not ok:
            error = err
        elif User.objects.filter(username__iexact=username_clean).exists():
            error = f"Username '{username_clean}' is already taken. Please choose another."

        if not error:
            ok, email_clean, err = validate_email_value(email)
            if not ok:
                error = err
            elif User.objects.filter(email__iexact=email_clean).exists():
                error = f"An account with email '{email_clean}' already exists. Please log in."
        else:
            email_clean = email

        if not error:
            ok, phone_clean, err = validate_phone_number(phone)
            if not ok:
                error = err
        else:
            phone_clean = phone

        if not error:
            ok, err = validate_password_strength(password, confirm_password, username_clean, email_clean)
            if not ok:
                error = err

        if not error:
            temp_user = User(username=username_clean, email=email_clean)
            try:
                validate_password(password, user=temp_user)
            except ValidationError as exc:
                error = exc.messages[0] if exc.messages else "Password does not meet security requirements."

        if error:
            return render(
                request,
                "register.html",
                {
                    "error": error,
                    "username": username,
                    "email": email,
                    "phone": phone,
                },
            )

        try:
            user = User.objects.create_user(
                username=username_clean,
                email=email_clean,
                password=password,
            )
            UserProfile.objects.create(user=user, phone_number=phone_clean)
        except IntegrityError:
            return render(
                request,
                "register.html",
                {
                    "error": "An account with this username or email already exists.",
                    "username": username,
                    "email": email,
                    "phone": phone,
                },
            )

        messages.success(
            request,
            f"Account created for {user.username}! Please sign in to continue.",
        )
        return redirect("login")

    return render(request, "register.html")


@require_POST
def logout_user(request):
    """POST-only logout to protect against CSRF logout attacks."""
    logout(request)
    return redirect("login")


# ================= LEGACY MOBILE AUTH ALIASES (token-backed) =================

def api_csrf(request):
    """Provides a CSRF token for web/legacy clients."""
    token = get_token(request)
    return JsonResponse({"csrfToken": token, "authenticated": request.user.is_authenticated})


@csrf_exempt
def api_login(request):
    """Legacy alias for /api/auth/login/ (issues Bearer token)."""
    from .api_views import api_auth_login
    return api_auth_login(request)


@csrf_exempt
def api_register(request):
    """Legacy alias for /api/auth/register/ (issues Bearer token)."""
    from .api_views import api_auth_register
    return api_auth_register(request)
