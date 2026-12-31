from datetime import timedelta
import json

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from SheSafe.auth_utils import authenticate_api_request

from .models import (
    AVATAR_CHOICES,
    AnonymousProfile,
    BlockedUser,
    ChatAbuseReport,
    ChatRequest,
    Conversation,
    Message,
)


MAX_MSG_LEN = 1000
MAX_REQUESTS_PER_HOUR = 15
MSG_RATE_WINDOW_SECONDS = 30
MSG_RATE_MAX = 20


def _json_body(request):
    if not request.body:
        return {}
    try:
        parsed = json.loads(request.body.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _require_active_profile(request):
    """Returns (profile, error_response_or_None). Supports both web session and mobile Bearer token."""
    user = authenticate_api_request(request)
    if user is None:
        return None, JsonResponse({"success": False, "message": "Authentication required."}, status=401)
    profile = AnonymousProfile.get_or_create_for_user(user)
    if profile.is_suspended:
        return None, JsonResponse(
            {
                "success": False,
                "suspended": True,
                "message": "Your Sakhi Connect account is suspended by moderation.",
            },
            status=403,
        )
    AnonymousProfile.objects.filter(pk=profile.pk).update(last_seen_at=timezone.now())
    return profile, None


@login_required
def sakhi_connect_page(request):
    profile = AnonymousProfile.get_or_create_for_user(request.user)
    return render(
        request,
        "sakhi_connect.html",
        {
            "profile": profile,
            "avatar_choices": AVATAR_CHOICES,
            "report_reasons": ChatAbuseReport.REASON_CHOICES,
        },
    )


@csrf_exempt
@require_http_methods(["GET", "PATCH", "POST"])
def api_me_profile(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    if request.method == "GET":
        return JsonResponse({"success": True, "profile": profile.to_public_dict()})

    data = _json_body(request)
    if data is None:
        return JsonResponse({"success": False, "message": "Invalid JSON."}, status=400)

    valid_avatars = {code for code, _ in AVATAR_CHOICES}
    if "avatar_key" in data:
        av = str(data.get("avatar_key") or "").strip()
        if av not in valid_avatars:
            return JsonResponse({"success": False, "message": "Invalid avatar choice."}, status=400)
        profile.avatar_key = av

    if "bio" in data:
        bio = str(data.get("bio") or "").strip()
        if len(bio) > 160:
            return JsonResponse({"success": False, "message": "Bio must be 160 characters or fewer."}, status=400)
        profile.bio = bio

    if "is_available" in data:
        profile.is_available = bool(data.get("is_available"))

    profile.save()
    return JsonResponse({"success": True, "profile": profile.to_public_dict()})


@require_GET
def api_community_members(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    blocked_ids = set(
        BlockedUser.objects.filter(blocker=profile).values_list("blocked_id", flat=True)
    ) | set(
        BlockedUser.objects.filter(blocked=profile).values_list("blocker_id", flat=True)
    )

    members = (
        AnonymousProfile.objects.filter(is_available=True, is_suspended=False)
        .exclude(pk=profile.pk)
        .exclude(pk__in=blocked_ids)
        .order_by("-last_seen_at")[:40]
    )

    # Mark if there is already a pending request or active conversation
    pending_out = set(
        ChatRequest.objects.filter(sender=profile, status="pending").values_list("recipient_id", flat=True)
    )
    pending_in = set(
        ChatRequest.objects.filter(recipient=profile, status="pending").values_list("sender_id", flat=True)
    )

    result = []
    for m in members:
        item = m.to_public_dict()
        item["request_state"] = (
            "outgoing_pending" if m.id in pending_out else ("incoming_pending" if m.id in pending_in else "none")
        )
        result.append(item)

    return JsonResponse({"success": True, "members": result})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_chat_requests(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    if request.method == "GET":
        incoming = ChatRequest.objects.select_related("sender", "recipient").filter(
            recipient=profile, status="pending"
        )
        outgoing = ChatRequest.objects.select_related("sender", "recipient").filter(
            sender=profile, status="pending"
        )
        return JsonResponse({
            "success": True,
            "incoming": [r.to_dict(profile) for r in incoming],
            "outgoing": [r.to_dict(profile) for r in outgoing],
        })

    data = _json_body(request)
    if data is None:
        return JsonResponse({"success": False, "message": "Invalid JSON."}, status=400)

    target_username = str(data.get("recipient_username") or "").strip()
    intro_note = str(data.get("intro_note") or "").strip()[:200]

    if not target_username:
        return JsonResponse({"success": False, "message": "Recipient anonymous username is required."}, status=400)

    recipient = AnonymousProfile.objects.filter(
        anonymous_username=target_username, is_suspended=False
    ).first()
    if recipient is None:
        return JsonResponse({"success": False, "message": "Community member not found or unavailable."}, status=404)
    if recipient.id == profile.id:
        return JsonResponse({"success": False, "message": "You cannot send a chat request to yourself."}, status=400)
    if BlockedUser.is_blocked_between(profile, recipient):
        return JsonResponse({"success": False, "message": "Cannot send request to this member."}, status=403)

    # Rate limit outgoing chat requests
    hour_ago = timezone.now() - timedelta(hours=1)
    if ChatRequest.objects.filter(sender=profile, created_at__gte=hour_ago).count() >= MAX_REQUESTS_PER_HOUR:
        return JsonResponse(
            {"success": False, "message": "Too many chat requests sent recently. Please try again later."},
            status=429,
        )

    existing = ChatRequest.objects.filter(
        Q(sender=profile, recipient=recipient) | Q(sender=recipient, recipient=profile),
        status="pending",
    ).first()
    if existing:
        return JsonResponse(
            {"success": False, "message": "A pending chat request already exists between you and this member."},
            status=400,
        )

    req_obj = ChatRequest.objects.create(
        sender=profile,
        recipient=recipient,
        intro_note=intro_note,
        status="pending",
    )
    return JsonResponse(
        {"success": True, "message": "Private chat request sent.", "request": req_obj.to_dict(profile)},
        status=201,
    )


@csrf_exempt
@require_POST
def api_chat_request_action(request, request_id, action):
    profile, err = _require_active_profile(request)
    if err:
        return err

    req_obj = ChatRequest.objects.select_related("sender", "recipient").filter(id=request_id).first()
    if req_obj is None:
        return JsonResponse({"success": False, "message": "Chat request not found."}, status=404)

    if action in {"accept", "reject"}:
        if req_obj.recipient_id != profile.id:
            return JsonResponse({"success": False, "message": "Not authorized for this chat request."}, status=403)
    elif action == "cancel":
        if req_obj.sender_id != profile.id:
            return JsonResponse({"success": False, "message": "Only the sender can cancel this request."}, status=403)
    else:
        return JsonResponse({"success": False, "message": "Invalid action."}, status=400)

    if req_obj.status != "pending":
        return JsonResponse({"success": False, "message": "This request has already been processed."}, status=400)

    if action == "accept":
        if BlockedUser.is_blocked_between(req_obj.sender, req_obj.recipient):
            return JsonResponse({"success": False, "message": "Cannot accept request due to a block."}, status=403)
        req_obj.status = "accepted"
        req_obj.responded_at = timezone.now()
        req_obj.save(update_fields=["status", "responded_at"])
        conv, _ = Conversation.get_or_create_pair(req_obj.sender, req_obj.recipient)
        return JsonResponse({
            "success": True,
            "message": "Chat request accepted.",
            "conversation_id": conv.id,
        })

    req_obj.status = "rejected" if action == "reject" else "cancelled"
    req_obj.responded_at = timezone.now()
    req_obj.save(update_fields=["status", "responded_at"])
    return JsonResponse({"success": True, "message": f"Chat request {req_obj.status}."})


@require_GET
def api_conversations(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    convs = Conversation.objects.select_related("participant_one", "participant_two").filter(
        Q(participant_one=profile, hidden_by_one=False) | Q(participant_two=profile, hidden_by_two=False)
    )

    items = []
    for c in convs:
        peer = c.other_participant(profile)
        if peer is None or peer.is_suspended or BlockedUser.is_blocked_between(profile, peer):
            continue
        last_msg = c.messages.order_by("-created_at").first()
        unread_count = c.messages.exclude(sender=profile).exclude(status="read").count()
        items.append({
            "id": c.id,
            "peer": peer.to_public_dict(),
            "last_message": (last_msg.get_body()[:80] if last_msg else ""),
            "last_message_at": (last_msg.created_at.isoformat() if last_msg else c.updated_at.isoformat()),
            "unread_count": unread_count,
        })

    return JsonResponse({"success": True, "conversations": items})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_conversation_messages(request, conversation_id):
    profile, err = _require_active_profile(request)
    if err:
        return err

    conv = Conversation.objects.select_related("participant_one", "participant_two").filter(
        id=conversation_id
    ).first()
    if conv is None or not conv.has_participant(profile):
        return JsonResponse({"success": False, "message": "Conversation not found."}, status=404)

    peer = conv.other_participant(profile)
    if BlockedUser.is_blocked_between(profile, peer):
        return JsonResponse({"success": False, "message": "This conversation is blocked."}, status=403)

    if request.method == "GET":
        # Mark incoming messages as read
        updated = (
            Message.objects.filter(conversation=conv)
            .exclude(sender=profile)
            .exclude(status="read")
            .update(status="read", read_at=timezone.now())
        )
        if updated:
            channel_layer = get_channel_layer()
            if channel_layer:
                async_to_sync(channel_layer.group_send)(
                    f"sakhi_chat_{conv.id}",
                    {
                        "type": "read_receipt",
                        "reader_username": profile.anonymous_username,
                        "read_at": timezone.now().isoformat(),
                    },
                )

        msgs = conv.messages.select_related("sender").order_by("created_at")[:200]
        return JsonResponse({
            "success": True,
            "conversation": {
                "id": conv.id,
                "peer": peer.to_public_dict(),
            },
            "messages": [m.to_dict(profile) for m in msgs],
        })

    # POST (REST send fallback + broadcasts to live WebSocket group)
    data = _json_body(request)
    if data is None:
        return JsonResponse({"success": False, "message": "Invalid JSON."}, status=400)
    body = str(data.get("body") or "").strip()
    if not body or len(body) > MAX_MSG_LEN:
        return JsonResponse(
            {"success": False, "message": f"Message must be 1–{MAX_MSG_LEN} characters."},
            status=400,
        )

    cutoff = timezone.now() - timedelta(seconds=MSG_RATE_WINDOW_SECONDS)
    if Message.objects.filter(sender=profile, created_at__gte=cutoff).count() >= MSG_RATE_MAX:
        return JsonResponse(
            {"success": False, "message": "Sending too fast. Please wait a moment."},
            status=429,
        )

    msg = Message(conversation=conv, sender=profile, status="delivered", delivered_at=timezone.now())
    msg.set_body(body)
    msg.save()

    conv.hidden_by_one = False
    conv.hidden_by_two = False
    conv.save(update_fields=["hidden_by_one", "hidden_by_two", "updated_at"])

    msg_dict = msg.to_dict(profile)
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(
            f"sakhi_chat_{conv.id}",
            {
                "type": "chat_broadcast",
                "message": {
                    "id": msg.id,
                    "conversation_id": conv.id,
                    "sender_username": profile.anonymous_username,
                    "sender_avatar": profile.avatar_key,
                    "body": body,
                    "status": msg.status,
                    "created_at": msg.created_at.isoformat() if msg.created_at else None,
                },
            },
        )

    return JsonResponse({"success": True, "message": msg_dict}, status=201)


@csrf_exempt
@require_POST
def api_conversation_hide(request, conversation_id):
    profile, err = _require_active_profile(request)
    if err:
        return err

    conv = Conversation.objects.filter(id=conversation_id).first()
    if conv is None or not conv.has_participant(profile):
        return JsonResponse({"success": False, "message": "Conversation not found."}, status=404)

    conv.set_hidden_for(profile, True)
    return JsonResponse({"success": True, "message": "Conversation removed from your chat list."})


@csrf_exempt
@require_POST
def api_block_user(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    data = _json_body(request)
    if data is None:
        return JsonResponse({"success": False, "message": "Invalid JSON."}, status=400)

    target_username = str(data.get("anonymous_username") or "").strip()
    reason = str(data.get("reason") or "").strip()[:200]
    target = AnonymousProfile.objects.filter(anonymous_username=target_username).first()
    if target is None or target.id == profile.id:
        return JsonResponse({"success": False, "message": "Member not found."}, status=404)

    BlockedUser.objects.get_or_create(
        blocker=profile,
        blocked=target,
        defaults={"reason": reason},
    )
    # Reject/cancel any pending requests between them
    ChatRequest.objects.filter(
        Q(sender=profile, recipient=target) | Q(sender=target, recipient=profile),
        status="pending",
    ).update(status="rejected", responded_at=timezone.now())

    return JsonResponse({"success": True, "message": f"Blocked {target.anonymous_username}."})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_abuse_reports(request):
    profile, err = _require_active_profile(request)
    if err:
        return err

    if request.method == "GET":
        reports = ChatAbuseReport.objects.select_related("reported_profile").filter(reporter=profile)
        return JsonResponse({
            "success": True,
            "reports": [r.to_reporter_dict() for r in reports[:30]],
        })

    data = _json_body(request)
    if data is None:
        return JsonResponse({"success": False, "message": "Invalid JSON."}, status=400)

    target_username = str(data.get("anonymous_username") or "").strip()
    reason = str(data.get("reason") or "").strip()
    details = str(data.get("details") or "").strip()
    conv_id = data.get("conversation_id")

    valid_reasons = {code for code, _ in ChatAbuseReport.REASON_CHOICES}
    if reason not in valid_reasons:
        return JsonResponse({"success": False, "message": "Please select a valid report reason."}, status=400)
    if len(details) < 10 or len(details) > 500:
        return JsonResponse({"success": False, "message": "Details must be between 10 and 500 characters."}, status=400)

    target = AnonymousProfile.objects.filter(anonymous_username=target_username).first()
    if target is None or target.id == profile.id:
        return JsonResponse({"success": False, "message": "Reported member not found."}, status=404)

    conv = None
    if conv_id:
        c = Conversation.objects.filter(id=conv_id).first()
        if c and c.has_participant(profile) and c.has_participant(target):
            conv = c

    report = ChatAbuseReport.objects.create(
        reporter=profile,
        reported_profile=target,
        conversation=conv,
        reason=reason,
        details=details,
    )
    return JsonResponse(
        {
            "success": True,
            "message": "Abuse report submitted confidentially for moderation review.",
            "report": report.to_reporter_dict(),
        },
        status=201,
    )
