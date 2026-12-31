from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from . import views
from contacts import views as contacts_views
from reports import views as reports_views
from resources import views as resources_views
from safety import views as safety_views

urlpatterns = [
    path("admin/", admin.site.urls),

    # Web pages
    path("", views.home, name="home"),
    path("login/", views.login_page, name="login"),
    path("register/", views.register_page, name="register"),
    path("logout/", views.logout_user, name="logout"),

    # Legacy mobile auth aliases (now token-backed)
    path("accounts/csrf/", views.api_csrf, name="api_csrf"),
    path("accounts/login/api/", views.api_login, name="api_login"),
    path("accounts/register/api/", views.api_register, name="api_register"),

    # Unified Mobile & Web REST JSON API v5
    path("api/", include("SheSafe.api_urls")),

    # Safety check-in web routes
    path("checkin/", safety_views.checkin, name="checkin"),
    path("checkin/complete/<int:checkin_id>/", safety_views.complete_checkin, name="complete_checkin"),
    path("checkin/cancel/<int:checkin_id>/", safety_views.cancel_checkin, name="cancel_checkin"),

    # Safety report web routes
    path("safety-report/", reports_views.safety_report, name="safety_report"),
    path("safety-report/<int:report_id>/evidence/", reports_views.download_report_evidence, name="report_evidence"),

    # Trusted contacts web routes (primary path + included sub-routes)
    path("trusted-contacts/", contacts_views.trusted_contacts, name="trusted_contacts"),
    path("trusted-contacts/delete/<int:contact_id>/", contacts_views.delete_contact, name="delete_contact_legacy"),
    path("contacts/", include("contacts.urls")),

    # Resources
    path("resources/", resources_views.resources_page, name="resources"),

    # Women Safety Intelligence & Live Alert Map
    path("safety-map/", include("intelligence.urls")),
    path("api/intelligence/", include("intelligence.api_urls")),

    # Sakhi Connect — Anonymous 1-to-1 Private Chat
    path("sakhi-connect/", include("sakhi_connect.urls")),
]

# Only serve static files via Django in DEBUG (WhiteNoise serves static in production).
# Report evidence files are ALWAYS served via the authenticated owner-checked view
# rather than unrestricted /media/ serving in production.
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
