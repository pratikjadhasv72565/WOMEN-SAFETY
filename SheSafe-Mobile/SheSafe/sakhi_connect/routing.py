from django.urls import path
from . import consumers

websocket_urlpatterns = [
    path("ws/sakhi-connect/<int:conversation_id>/", consumers.SakhiChatConsumer.as_asgi()),
]
