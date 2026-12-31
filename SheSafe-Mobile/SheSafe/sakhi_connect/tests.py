import json

from asgiref.sync import sync_to_async
from channels.auth import AuthMiddlewareStack
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import Client, TransactionTestCase

from sakhi_connect.models import (
    AnonymousProfile,
    BlockedUser,
    ChatAbuseReport,
    ChatRequest,
    Conversation,
    Message,
)
from sakhi_connect.routing import websocket_urlpatterns


class SakhiConnectTests(TransactionTestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            username="real_priya",
            email="priya_secret@example.com",
            password="StrongPassword!123",
        )
        self.user2 = User.objects.create_user(
            username="real_ananya",
            email="ananya_secret@example.com",
            password="StrongPassword!123",
        )
        self.user3 = User.objects.create_user(
            username="real_intruder",
            email="intruder@example.com",
            password="StrongPassword!123",
        )
        self.p1 = AnonymousProfile.get_or_create_for_user(self.user1)
        self.p2 = AnonymousProfile.get_or_create_for_user(self.user2)
        self.p3 = AnonymousProfile.get_or_create_for_user(self.user3)

    def test_anonymous_usernames_and_no_pii_exposure(self):
        c = Client()
        c.force_login(self.user1)

        resp = c.get("/sakhi-connect/api/members/")
        self.assertEqual(resp.status_code, 200)
        raw = json.dumps(resp.json())
        self.assertIn(self.p2.anonymous_username, raw)
        # Real usernames and emails must NEVER appear
        self.assertNotIn("real_ananya", raw)
        self.assertNotIn("ananya_secret@example.com", raw)
        self.assertNotIn("real_priya", raw)

    def test_request_acceptance_private_chat_unread_and_third_party_isolation(self):
        c1 = Client()
        c2 = Client()
        c3 = Client()
        c1.force_login(self.user1)
        c2.force_login(self.user2)
        c3.force_login(self.user3)

        # Cannot access non-existent conversation
        self.assertEqual(c1.get("/sakhi-connect/api/conversations/9999/messages/").status_code, 404)

        # 1. Send chat request before messaging
        req_res = c1.post(
            "/sakhi-connect/api/requests/",
            data=json.dumps({"recipient_username": self.p2.anonymous_username, "intro_note": "Hi Sakhi"}),
            content_type="application/json",
        )
        self.assertEqual(req_res.status_code, 201)
        req_id = req_res.json()["request"]["id"]

        # 2. User 3 cannot accept User 2's request
        self.assertEqual(c3.post(f"/sakhi-connect/api/requests/{req_id}/accept/").status_code, 403)

        # 3. User 2 accepts request -> creates canonical 2-person conversation
        acc = c2.post(f"/sakhi-connect/api/requests/{req_id}/accept/")
        self.assertEqual(acc.status_code, 200)
        conv_id = acc.json()["conversation_id"]
        conv = Conversation.objects.get(id=conv_id)
        self.assertTrue(conv.has_participant(self.p1))
        self.assertTrue(conv.has_participant(self.p2))
        self.assertFalse(conv.has_participant(self.p3))

        # 4. User 1 sends message (stored encrypted at rest)
        send_res = c1.post(
            f"/sakhi-connect/api/conversations/{conv_id}/messages/",
            data=json.dumps({"body": "Hello sister, thank you for connecting."}),
            content_type="application/json",
        )
        self.assertEqual(send_res.status_code, 201)
        db_msg = Message.objects.first()
        self.assertNotEqual(db_msg.encrypted_body, "Hello sister, thank you for connecting.")
        self.assertEqual(db_msg.get_body(), "Hello sister, thank you for connecting.")

        # 5. Unread count for User 2 is 1 before reading
        list2 = c2.get("/sakhi-connect/api/conversations/").json()
        self.assertEqual(list2["conversations"][0]["unread_count"], 1)

        # 6. Third user CANNOT read or post to this conversation by ID tampering
        self.assertEqual(c3.get(f"/sakhi-connect/api/conversations/{conv_id}/messages/").status_code, 404)
        self.assertEqual(
            c3.post(
                f"/sakhi-connect/api/conversations/{conv_id}/messages/",
                data=json.dumps({"body": "Intruder message"}),
                content_type="application/json",
            ).status_code,
            404,
        )

        # 7. User 2 reads messages -> unread count resets to 0
        msgs2 = c2.get(f"/sakhi-connect/api/conversations/{conv_id}/messages/")
        self.assertEqual(msgs2.status_code, 200)
        self.assertEqual(len(msgs2.json()["messages"]), 1)
        list2_after = c2.get("/sakhi-connect/api/conversations/").json()
        self.assertEqual(list2_after["conversations"][0]["unread_count"], 0)

        # 8. Block stops further messaging
        blk = c2.post(
            "/sakhi-connect/api/block/",
            data=json.dumps({"anonymous_username": self.p1.anonymous_username}),
            content_type="application/json",
        )
        self.assertEqual(blk.status_code, 200)
        blocked_send = c1.post(
            f"/sakhi-connect/api/conversations/{conv_id}/messages/",
            data=json.dumps({"body": "Can you still see this?"}),
            content_type="application/json",
        )
        self.assertEqual(blocked_send.status_code, 403)

    def test_abuse_report_submission_and_own_reports_view(self):
        c = Client()
        c.force_login(self.user1)
        res = c.post(
            "/sakhi-connect/api/reports/",
            data=json.dumps({
                "anonymous_username": self.p3.anonymous_username,
                "reason": "pii_request",
                "details": "Asked for my personal phone number repeatedly.",
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        mine = c.get("/sakhi-connect/api/reports/").json()
        self.assertEqual(len(mine["reports"]), 1)
        self.assertEqual(mine["reports"][0]["reported_username"], self.p3.anonymous_username)

    async def test_realtime_websocket_delivery_and_unauthorized_rejection(self):
        conv, _ = await sync_to_async(Conversation.get_or_create_pair)(self.p1, self.p2)
        ws_app = AuthMiddlewareStack(URLRouter(websocket_urlpatterns))

        # 1. Anonymous (unauthenticated) WebSocket rejected
        anon_comm = WebsocketCommunicator(ws_app, f"/ws/sakhi-connect/{conv.id}/")
        connected, _ = await anon_comm.connect()
        self.assertFalse(connected)

        # 2. Third user (non-participant) WebSocket rejected
        comm3 = WebsocketCommunicator(ws_app, f"/ws/sakhi-connect/{conv.id}/")
        comm3.scope["user"] = self.user3
        connected3, _ = await comm3.connect()
        self.assertFalse(connected3)

        # 3. Participant 1 & Participant 2 connect and exchange real-time message
        comm1 = WebsocketCommunicator(ws_app, f"/ws/sakhi-connect/{conv.id}/")
        comm1.scope["user"] = self.user1
        ok1, _ = await comm1.connect()
        self.assertTrue(ok1)

        comm2 = WebsocketCommunicator(ws_app, f"/ws/sakhi-connect/{conv.id}/")
        comm2.scope["user"] = self.user2
        ok2, _ = await comm2.connect()
        self.assertTrue(ok2)

        await comm1.send_json_to({"type": "chat.message", "body": "Real-time hello Sakhi!"})
        recv1 = await comm1.receive_json_from()
        recv2 = await comm2.receive_json_from()
        self.assertEqual(recv1["type"], "chat.message")
        self.assertEqual(recv1["message"]["body"], "Real-time hello Sakhi!")
        self.assertTrue(recv1["message"]["is_mine"])
        self.assertEqual(recv2["message"]["body"], "Real-time hello Sakhi!")
        self.assertFalse(recv2["message"]["is_mine"])

        await comm1.disconnect()
        await comm2.disconnect()

    def test_mobile_bearer_token_auth_on_sakhi_connect_apis(self):
        from safety.models import AuthToken

        tok1, _ = AuthToken.issue(self.user1, device_name="mobile-1")
        tok2, _ = AuthToken.issue(self.user2, device_name="mobile-2")
        h1 = {"HTTP_AUTHORIZATION": f"Bearer {tok1}"}
        h2 = {"HTTP_AUTHORIZATION": f"Bearer {tok2}"}

        c = Client()
        p_res = c.get("/sakhi-connect/api/profile/", **h1)
        self.assertEqual(p_res.status_code, 200)
        self.assertEqual(p_res.json()["profile"]["anonymous_username"], self.p1.anonymous_username)

        req_res = c.post(
            "/sakhi-connect/api/requests/",
            data=json.dumps({"recipient_username": self.p2.anonymous_username}),
            content_type="application/json",
            **h1,
        )
        self.assertEqual(req_res.status_code, 201)
        req_id = req_res.json()["request"]["id"]

        acc = c.post(f"/sakhi-connect/api/requests/{req_id}/accept/", **h2)
        self.assertEqual(acc.status_code, 200)
        conv_id = acc.json()["conversation_id"]

        msg_res = c.post(
            f"/sakhi-connect/api/conversations/{conv_id}/messages/",
            data=json.dumps({"body": "Mobile Bearer token message!"}),
            content_type="application/json",
            **h1,
        )
        self.assertEqual(msg_res.status_code, 201)
        self.assertEqual(msg_res.json()["message"]["body"], "Mobile Bearer token message!")
