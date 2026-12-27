from SheSafe.validators import normalize_phone
from .models import TrustedContact


def primary_contact_processor(request):
    """
    Exposes the authenticated user's primary contact details globally to templates
    so SOS can offer immediate direct phone calling without network delays.
    """
    if request.user.is_authenticated:
        primary = (
            TrustedContact.objects.filter(user=request.user, is_primary=True).first()
            or TrustedContact.objects.filter(user=request.user).first()
        )
        if primary:
            return {
                "primary_contact_id": primary.id,
                "primary_contact_name": primary.name,
                "primary_contact_phone": normalize_phone(primary.phone),
                "primary_contact_display_phone": primary.phone,
                "has_trusted_contact": True,
            }

    return {
        "primary_contact_id": "",
        "primary_contact_name": "National Emergency Services",
        "primary_contact_phone": "112",
        "primary_contact_display_phone": "112",
        "has_trusted_contact": False,
    }
