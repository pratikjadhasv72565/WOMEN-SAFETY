import json
from datetime import timedelta

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.utils import timezone

from .models import AnonymousProfile, BlockedUser, Conversation, Message


MAX_MSG_LEN = 1000
RATE_WINDOW_SECONDS = 30
RATE_MAX_MESSAGES = 20


class SakhiChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        try:
            self.conversation_id = int(self.scope["url_route"]["kwargs"]["conversation_id"])
        except (KeyError, TypeError, ValueError):
            await self.close(code=4003)
            return

        allowed, profile_id, anon_username = await self._authorize_connection(
            user.id, self.conversation_id
        )
        if not allowed:
            await self.close(code=4003)
            return

        self.profile_id = profile_id
        self.anon_username = anon_username
        self.group_name = f"sakhi_chat_{self.conversation_id}"

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except ValueError:
            await self.send(text_data=json.dumps({"type": "error", "message": "Invalid JSON."}))
            return

        event_type = payload.get("type")
        if event_type == "chat.read":
            marked = await self._mark_incoming_read(self.conversation_id, self.profile_id)
            if marked:
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        "type": "read_receipt",
                        "reader_username": self.anon_username,
                        "read_at": timezone.now().isoformat(),
                    },
                )
            return

        if event_type == "chat.message":
            raw_body = str(payload.get("body") or "").strip()
            if not raw_body or len(raw_body) > MAX_MSG_LEN:
                await self.send(
                    text_data=json.dumps(
                        {"type": "error", "message": f"Message must be 1–{MAX_MSG_LEN} characters."}
                    )
                )
                return

            ok, err_msg, msg_data = await self._persist_message(
                self.conversation_id, self.profile_id, raw_body
            )
            if not ok:
                await self.send(text_data=json.dumps({"type": "error", "message": err_msg}))
                return

            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "chat_broadcast",
                    "message": msg_data,
                },
            )

    async def chat_broadcast(self, event):
        msg = dict(event["message"])
        msg["is_mine"] = msg.get("sender_username") == self.anon_username
        await self.send(text_data=json.dumps({"type": "chat.message", "message": msg}))

    async def read_receipt(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "chat.read",
                    "reader_username": event["reader_username"],
                    "read_at": event["read_at"],
                }
            )
        )

    @database_sync_to_async
    def _authorize_connection(self, user_id: int, conv_id: int):
        profile = AnonymousProfile.objects.filter(user_id=user_id).first()
        if profile is None or profile.is_suspended:
            return False, None, None
        conv = Conversation.objects.select_related("participant_one", "participant_two").filter(
            id=conv_id
        ).first()
        if conv is None or not conv.has_participant(profile):
            return False, None, None
        peer = conv.other_participant(profile)
        if peer is None or peer.is_suspended:
            return False, None, None
        if BlockedUser.is_blocked_between(profile, peer):
            return False, None, None
        AnonymousProfile.objects.filter(pk=profile.pk).update(last_seen_at=timezone.now())
        return True, profile.id, profile.anonymous_username

    @database_sync_to_async
    def _persist_message(self, conv_id: int, profile_id: int, body: str):
        profile = AnonymousProfile.objects.filter(pk=profile_id).first()
        if profile is None or profile.is_suspended:
            return False, "Your community account is suspended.", None
        conv = Conversation.objects.select_related("participant_one", "participant_two").filter(
            id=conv_id
        ).first()
        if conv is None or not conv.has_participant(profile):
            return False, "Conversation access denied.", None
        peer = conv.other_participant(profile)
        if peer is None or peer.is_suspended:
            return False, "Recipient is unavailable.", None
        if BlockedUser.is_blocked_between(profile, peer):
            return False, "Messaging is disabled because one participant blocked the other.", None

        cutoff = timezone.now() - timedelta(seconds=RATE_WINDOW_SECONDS)
        recent_count = Message.objects.filter(sender=profile, created_at__gte=cutoff).count()
        if recent_count >= RATE_MAX_MESSAGES:
            return False, "You are sending messages too fast. Please wait a moment.", None

        msg = Message(conversation=conv, sender=profile, status="delivered", delivered_at=timezone.now())
        msg.set_body(body)
        msg.save()

        # Unhide conversation if previously hidden and update timestamp
        conv.hidden_by_one = False
        conv.hidden_by_two = False
        conv.save(update_fields=["hidden_by_one", "hidden_by_two", "updated_at"])

        return True, None, {
            "id": msg.id,
            "conversation_id": conv.id,
            "sender_username": profile.anonymous_username,
            "sender_avatar": profile.avatar_key,
            "body": body,
            "status": msg.status,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }

    @database_sync_to_async
    def _mark_incoming_read(self, conv_id: int, profile_id: int) -> bool:
        updated = (
            Message.objects.filter(conversation_id=conv_id)
            .exclude(sender_id=profile_id)
            .exclude(status="read")
            .update(status="read", read_at=timezone.now())
        )
        return updated > 0
