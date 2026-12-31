from django.urls import path
from . import views

urlpatterns = [
    path("", views.sakhi_connect_page, name="sakhi_connect"),
    path("api/profile/", views.api_me_profile, name="sakhi_api_profile"),
    path("api/members/", views.api_community_members, name="sakhi_api_members"),
    path("api/requests/", views.api_chat_requests, name="sakhi_api_requests"),
    path("api/requests/<int:request_id>/<str:action>/", views.api_chat_request_action, name="sakhi_api_request_action"),
    path("api/conversations/", views.api_conversations, name="sakhi_api_conversations"),
    path("api/conversations/<int:conversation_id>/messages/", views.api_conversation_messages, name="sakhi_api_messages"),
    path("api/conversations/<int:conversation_id>/hide/", views.api_conversation_hide, name="sakhi_api_hide"),
    path("api/block/", views.api_block_user, name="sakhi_api_block"),
    path("api/reports/", views.api_abuse_reports, name="sakhi_api_reports"),
]
