from django.urls import path
from . import api_views

urlpatterns = [
    # Health & shared configuration
    path("health/", api_views.api_health, name="api_health"),
    path("config/", api_views.api_config, name="api_config"),

    # Authentication (Bearer token)
    path("auth/login/", api_views.api_auth_login, name="api_auth_login"),
    path("auth/register/", api_views.api_auth_register, name="api_auth_register"),
    path("auth/logout/", api_views.api_auth_logout, name="api_auth_logout"),
    path("auth/me/", api_views.api_auth_me, name="api_auth_me"),

    # Dashboard
    path("dashboard/", api_views.api_dashboard, name="api_dashboard"),

    # Trusted Contacts
    path("contacts/", api_views.api_contacts, name="api_contacts"),
    path("contacts/<int:contact_id>/", api_views.api_contact_detail, name="api_contact_detail"),
    path("contacts/<int:contact_id>/set-primary/", api_views.api_contact_set_primary, name="api_contact_set_primary"),

    # Emergency SOS
    path("sos/", api_views.api_sos, name="api_sos"),
    path("sos/<int:alert_id>/resolve/", api_views.api_sos_status, {"new_status": "resolved"}, name="api_sos_resolve"),
    path("sos/<int:alert_id>/cancel/", api_views.api_sos_status, {"new_status": "cancelled"}, name="api_sos_cancel"),

    # Safety Check-Ins
    path("checkins/", api_views.api_checkins, name="api_checkins"),
    path("checkins/<int:checkin_id>/", api_views.api_checkin_detail, name="api_checkin_detail"),
    path("checkins/<int:checkin_id>/complete/", api_views.api_checkin_transition, {"new_status": "completed"}, name="api_checkin_complete"),
    path("checkins/<int:checkin_id>/cancel/", api_views.api_checkin_transition, {"new_status": "cancelled"}, name="api_checkin_cancel"),

    # Incident / Safety Reports
    path("reports/", api_views.api_reports, name="api_reports"),
    path("reports/<int:report_id>/", api_views.api_report_detail, name="api_report_detail"),
    path("reports/<int:report_id>/evidence/", api_views.api_report_evidence, name="api_report_evidence"),
]
