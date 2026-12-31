/* Sakhi Connect — Real-Time WebSocket + REST Anonymous Chat Client */
(function () {
    const AVATAR_EMOJI = {
        lotus: "🪷",
        shield: "🛡️",
        star: "⭐",
        butterfly: "🦋",
        moon: "🌙",
        sun: "🌅",
        heart: "💜",
        dove: "🕊️",
    };

    let activeConversationId = null;
    let activePeerUsername = null;
    let socket = null;
    let reconnectTimer = null;
    let reconnectAttempts = 0;

    function getCookie(name) {
        const parts = (document.cookie || "").split(";");
        for (const p of parts) {
            const c = p.trim();
            if (c.startsWith(name + "=")) {
                return decodeURIComponent(c.substring(name.length + 1));
            }
        }
        return "";
    }

    function apiFetch(url, options = {}) {
        const headers = Object.assign(
            {
                "Content-Type": "application/json",
                "X-CSRFToken": getCookie("csrftoken"),
            },
            options.headers || {}
        );
        return fetch(url, Object.assign({ credentials: "same-origin" }, options, { headers })).then((r) =>
            r.json().then((data) => ({ ok: r.ok, status: r.status, data }))
        );
    }

    function avatarChar(key) {
        return AVATAR_EMOJI[key] || "🪷";
    }

    // Sidebar tabs
    document.querySelectorAll(".s-tab").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll(".s-tab").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".s-pane").forEach((p) => p.classList.remove("active"));
            btn.classList.add("active");
            const pane = document.getElementById(btn.dataset.pane);
            if (pane) pane.classList.add("active");
        });
    });

    // Modals
    document.querySelectorAll("[data-close]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const m = document.getElementById(btn.dataset.close);
            if (m) m.classList.remove("open");
        });
    });
    const openProfBtn = document.getElementById("openProfileModalBtn");
    if (openProfBtn) {
        openProfBtn.addEventListener("click", () => document.getElementById("profileModal").classList.add("open"));
    }

    const profileForm = document.getElementById("profileForm");
    if (profileForm) {
        profileForm.addEventListener("submit", (e) => {
            e.preventDefault();
            apiFetch("/sakhi-connect/api/profile/", {
                method: "PATCH",
                body: JSON.stringify({
                    avatar_key: document.getElementById("avatarSelect").value,
                    bio: document.getElementById("bioInput").value,
                    is_available: document.getElementById("availCheck").checked,
                }),
            }).then(({ ok, data }) => {
                if (!ok || !data.success) {
                    alert(data.message || "Could not update profile.");
                    return;
                }
                document.getElementById("myAvatarEmoji").textContent = avatarChar(data.profile.avatar_key);
                document.getElementById("profileModal").classList.remove("open");
            });
        });
    }

    function loadConversations() {
        apiFetch("/sakhi-connect/api/conversations/").then(({ ok, data }) => {
            const container = document.getElementById("paneChats");
            if (!container || !ok) return;
            container.innerHTML = "";
            const list = data.conversations || [];
            if (!list.length) {
                const empty = document.createElement("p");
                empty.style.cssText = "font-size:12.5px;color:#645e6d;padding:8px;";
                empty.textContent = "No active conversations yet. Check Requests or Discover to connect.";
                container.appendChild(empty);
                return;
            }
            list.forEach((c) => {
                const item = document.createElement("div");
                item.className = "list-item" + (c.id === activeConversationId ? " active" : "");

                const av = document.createElement("div");
                av.className = "avatar-circle";
                av.textContent = avatarChar(c.peer.avatar_key);

                const main = document.createElement("div");
                main.className = "item-main";
                const title = document.createElement("strong");
                title.textContent = c.peer.anonymous_username;
                const sub = document.createElement("small");
                sub.textContent = c.last_message || "Tap to start chatting";
                main.appendChild(title);
                main.appendChild(sub);

                item.appendChild(av);
                item.appendChild(main);

                if (c.unread_count > 0) {
                    const badge = document.createElement("span");
                    badge.className = "unread-badge";
                    badge.textContent = String(c.unread_count);
                    item.appendChild(badge);
                }

                item.addEventListener("click", () => openConversation(c.id));
                container.appendChild(item);
            });
        });
    }

    function loadRequests() {
        apiFetch("/sakhi-connect/api/requests/").then(({ ok, data }) => {
            const container = document.getElementById("paneRequests");
            if (!container || !ok) return;
            container.innerHTML = "";

            const incoming = data.incoming || [];
            const outgoing = data.outgoing || [];

            const hIn = document.createElement("strong");
            hIn.style.fontSize = "12px";
            hIn.textContent = `Incoming Requests (${incoming.length})`;
            container.appendChild(hIn);

            if (!incoming.length) {
                const p = document.createElement("small");
                p.style.color = "#645e6d";
                p.textContent = "No incoming requests.";
                container.appendChild(p);
            }
            incoming.forEach((r) => {
                const box = document.createElement("div");
                box.className = "list-item";
                box.style.cursor = "default";
                box.style.flexDirection = "column";
                box.style.alignItems = "stretch";

                const top = document.createElement("div");
                top.style.cssText = "display:flex;align-items:center;gap:8px;";
                const av = document.createElement("div");
                av.className = "avatar-circle";
                av.textContent = avatarChar(r.peer.avatar_key);
                const info = document.createElement("div");
                info.className = "item-main";
                const nm = document.createElement("strong");
                nm.textContent = r.peer.anonymous_username;
                const nt = document.createElement("small");
                nt.textContent = r.intro_note || "Would like to chat privately.";
                info.appendChild(nm);
                info.appendChild(nt);
                top.appendChild(av);
                top.appendChild(info);

                const btns = document.createElement("div");
                btns.style.cssText = "display:flex;gap:6px;margin-top:6px;";
                const acc = document.createElement("button");
                acc.className = "mini-btn";
                acc.textContent = "Accept";
                acc.onclick = () => handleRequestAction(r.id, "accept");
                const rej = document.createElement("button");
                rej.className = "mini-btn danger";
                rej.textContent = "Reject";
                rej.onclick = () => handleRequestAction(r.id, "reject");
                btns.appendChild(acc);
                btns.appendChild(rej);

                box.appendChild(top);
                box.appendChild(btns);
                container.appendChild(box);
            });

            const hOut = document.createElement("strong");
            hOut.style.cssText = "font-size:12px;margin-top:8px;";
            hOut.textContent = `Sent Requests (${outgoing.length})`;
            container.appendChild(hOut);

            outgoing.forEach((r) => {
                const box = document.createElement("div");
                box.className = "list-item";
                box.style.cursor = "default";
                const info = document.createElement("div");
                info.className = "item-main";
                const nm = document.createElement("strong");
                nm.textContent = r.peer.anonymous_username;
                const st = document.createElement("small");
                st.textContent = "Pending acceptance";
                info.appendChild(nm);
                info.appendChild(st);
                const cancelBtn = document.createElement("button");
                cancelBtn.className = "mini-btn secondary";
                cancelBtn.textContent = "Cancel";
                cancelBtn.onclick = () => handleRequestAction(r.id, "cancel");
                box.appendChild(info);
                box.appendChild(cancelBtn);
                container.appendChild(box);
            });
        });
    }

    function handleRequestAction(id, action) {
        apiFetch(`/sakhi-connect/api/requests/${id}/${action}/`, { method: "POST" }).then(({ ok, data }) => {
            if (!ok || !data.success) {
                alert(data.message || "Action failed.");
                return;
            }
            loadRequests();
            loadConversations();
            loadDiscover();
            if (action === "accept" && data.conversation_id) {
                document.querySelector('.s-tab[data-pane="paneChats"]').click();
                openConversation(data.conversation_id);
            }
        });
    }

    function loadDiscover() {
        apiFetch("/sakhi-connect/api/members/").then(({ ok, data }) => {
            const container = document.getElementById("paneDiscover");
            if (!container || !ok) return;
            container.innerHTML = "";
            const members = data.members || [];
            if (!members.length) {
                const p = document.createElement("small");
                p.style.color = "#645e6d";
                p.textContent = "No other available community members right now.";
                container.appendChild(p);
                return;
            }
            members.forEach((m) => {
                const box = document.createElement("div");
                box.className = "list-item";
                box.style.cursor = "default";

                const av = document.createElement("div");
                av.className = "avatar-circle";
                av.textContent = avatarChar(m.avatar_key);

                const main = document.createElement("div");
                main.className = "item-main";
                const nm = document.createElement("strong");
                nm.textContent = m.anonymous_username;
                const bio = document.createElement("small");
                bio.textContent = m.bio || "Community member";
                main.appendChild(nm);
                main.appendChild(bio);

                const btn = document.createElement("button");
                btn.className = m.request_state === "none" ? "mini-btn" : "mini-btn secondary";
                btn.textContent = m.request_state === "none" ? "Connect" : "Pending";
                btn.disabled = m.request_state !== "none";
                btn.onclick = () => {
                    apiFetch("/sakhi-connect/api/requests/", {
                        method: "POST",
                        body: JSON.stringify({ recipient_username: m.anonymous_username }),
                    }).then(({ ok: rOk, data: rData }) => {
                        if (!rOk || !rData.success) {
                            alert(rData.message || "Could not send request.");
                            return;
                        }
                        loadDiscover();
                        loadRequests();
                    });
                };

                box.appendChild(av);
                box.appendChild(main);
                box.appendChild(btn);
                container.appendChild(box);
            });
        });
    }

    function loadReports() {
        apiFetch("/sakhi-connect/api/reports/").then(({ ok, data }) => {
            const container = document.getElementById("paneReports");
            if (!container || !ok) return;
            container.innerHTML = "";
            const reps = data.reports || [];
            if (!reps.length) {
                const p = document.createElement("small");
                p.style.color = "#645e6d";
                p.textContent = "You have not submitted any abuse reports.";
                container.appendChild(p);
                return;
            }
            reps.forEach((r) => {
                const box = document.createElement("div");
                box.className = "list-item";
                box.style.cursor = "default";
                box.style.flexDirection = "column";
                box.style.alignItems = "flex-start";
                const t = document.createElement("strong");
                t.textContent = `${r.reported_username} (${r.status_label})`;
                const s = document.createElement("small");
                s.textContent = r.reason_label;
                const d = document.createElement("small");
                d.style.whiteSpace = "normal";
                d.textContent = r.details;
                box.appendChild(t);
                box.appendChild(s);
                box.appendChild(d);
                container.appendChild(box);
            });
        });
    }

    function appendMessageBubble(msg) {
        const area = document.getElementById("messagesArea");
        if (!area) return;
        const empty = area.querySelector(".empty-chat");
        if (empty) empty.remove();

        const row = document.createElement("div");
        row.className = "msg-row " + (msg.is_mine ? "mine" : "theirs");

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble";
        bubble.textContent = msg.body; // XSS-safe textContent

        const meta = document.createElement("div");
        meta.className = "msg-meta";
        const timeStr = msg.created_at ? new Date(msg.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
        const statusStr = msg.is_mine ? ` • ${msg.status || "sent"}` : "";
        meta.textContent = `${timeStr}${statusStr}`;

        row.appendChild(bubble);
        row.appendChild(meta);
        area.appendChild(row);
        area.scrollTop = area.scrollHeight;
    }

    function openConversation(convId) {
        activeConversationId = convId;
        apiFetch(`/sakhi-connect/api/conversations/${convId}/messages/`).then(({ ok, data }) => {
            if (!ok || !data.success) {
                alert(data.message || "Could not open conversation.");
                return;
            }
            activePeerUsername = data.conversation.peer.anonymous_username;
            document.getElementById("chatHeader").style.display = "flex";
            document.getElementById("messageForm").style.display = "flex";
            document.getElementById("peerAvatar").textContent = avatarChar(data.conversation.peer.avatar_key);
            document.getElementById("peerUsername").textContent = activePeerUsername;

            const area = document.getElementById("messagesArea");
            area.innerHTML = "";
            const msgs = data.messages || [];
            if (!msgs.length) {
                const empty = document.createElement("div");
                empty.className = "empty-chat";
                empty.textContent = `Connected anonymously with ${activePeerUsername}. Say hello!`;
                area.appendChild(empty);
            } else {
                msgs.forEach(appendMessageBubble);
            }

            loadConversations();
            connectWebSocket(convId);
        });
    }

    function setWsStatus(text, isLive) {
        const pill = document.getElementById("wsStatusPill");
        if (!pill) return;
        pill.textContent = text;
        pill.className = "ws-pill" + (isLive ? " live" : "");
    }

    function connectWebSocket(convId) {
        if (reconnectTimer) {
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
        }
        if (socket) {
            socket.onclose = null;
            socket.close();
            socket = null;
        }
        const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = `${proto}//${window.location.host}/ws/sakhi-connect/${convId}/`;
        setWsStatus("Connecting...", false);

        try {
            socket = new WebSocket(wsUrl);
        } catch {
            setWsStatus("REST Fallback", false);
            return;
        }

        socket.onopen = () => {
            reconnectAttempts = 0;
            setWsStatus("Live", true);
            socket.send(JSON.stringify({ type: "chat.read" }));
        };

        socket.onmessage = (event) => {
            let payload;
            try {
                payload = JSON.parse(event.data);
            } catch {
                return;
            }
            if (payload.type === "chat.message" && payload.message) {
                if (payload.message.conversation_id === activeConversationId) {
                    appendMessageBubble(payload.message);
                    if (!payload.message.is_mine && socket && socket.readyState === WebSocket.OPEN) {
                        socket.send(JSON.stringify({ type: "chat.read" }));
                    }
                }
                loadConversations();
            } else if (payload.type === "error") {
                alert(payload.message || "Chat error.");
            }
        };

        socket.onclose = () => {
            setWsStatus("Reconnecting...", false);
            if (activeConversationId === convId && reconnectAttempts < 5) {
                const delay = Math.min(10000, 1000 * Math.pow(2, reconnectAttempts));
                reconnectAttempts += 1;
                reconnectTimer = setTimeout(() => connectWebSocket(convId), delay);
            }
        };
    }

    const msgForm = document.getElementById("messageForm");
    if (msgForm) {
        msgForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!activeConversationId) return;
            const input = document.getElementById("messageInput");
            const body = input.value.trim();
            if (!body) return;

            if (socket && socket.readyState === WebSocket.OPEN) {
                socket.send(JSON.stringify({ type: "chat.message", body }));
                input.value = "";
            } else {
                apiFetch(`/sakhi-connect/api/conversations/${activeConversationId}/messages/`, {
                    method: "POST",
                    body: JSON.stringify({ body }),
                }).then(({ ok, data }) => {
                    if (!ok || !data.success) {
                        alert(data.message || "Failed to send message.");
                        return;
                    }
                    input.value = "";
                    appendMessageBubble(data.message);
                    loadConversations();
                });
            }
        });
    }

    const hideBtn = document.getElementById("hideConvBtn");
    if (hideBtn) {
        hideBtn.addEventListener("click", () => {
            if (!activeConversationId) return;
            apiFetch(`/sakhi-connect/api/conversations/${activeConversationId}/hide/`, { method: "POST" }).then(() => {
                activeConversationId = null;
                activePeerUsername = null;
                if (socket) socket.close();
                document.getElementById("chatHeader").style.display = "none";
                document.getElementById("messageForm").style.display = "none";
                document.getElementById("messagesArea").innerHTML =
                    '<div class="empty-chat"><h3>Conversation closed</h3><p>Select another chat or discover a member.</p></div>';
                loadConversations();
            });
        });
    }

    const blockBtn = document.getElementById("blockPeerBtn");
    if (blockBtn) {
        blockBtn.addEventListener("click", () => {
            if (!activePeerUsername) return;
            if (!confirm(`Block ${activePeerUsername}? They will no longer be able to message or request you.`)) return;
            apiFetch("/sakhi-connect/api/block/", {
                method: "POST",
                body: JSON.stringify({ anonymous_username: activePeerUsername }),
            }).then(({ ok, data }) => {
                if (!ok || !data.success) {
                    alert(data.message || "Could not block user.");
                    return;
                }
                activeConversationId = null;
                activePeerUsername = null;
                if (socket) socket.close();
                document.getElementById("chatHeader").style.display = "none";
                document.getElementById("messageForm").style.display = "none";
                document.getElementById("messagesArea").innerHTML =
                    '<div class="empty-chat"><h3>Member blocked</h3><p>You will no longer receive messages from this member.</p></div>';
                loadConversations();
                loadDiscover();
            });
        });
    }

    const reportBtn = document.getElementById("reportPeerBtn");
    if (reportBtn) {
        reportBtn.addEventListener("click", () => {
            if (!activePeerUsername) return;
            document.getElementById("reportTargetName").textContent = activePeerUsername;
            document.getElementById("reportModal").classList.add("open");
        });
    }

    const abuseForm = document.getElementById("abuseReportForm");
    if (abuseForm) {
        abuseForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!activePeerUsername) return;
            apiFetch("/sakhi-connect/api/reports/", {
                method: "POST",
                body: JSON.stringify({
                    anonymous_username: activePeerUsername,
                    conversation_id: activeConversationId,
                    reason: document.getElementById("reportReason").value,
                    details: document.getElementById("reportDetails").value,
                }),
            }).then(({ ok, data }) => {
                if (!ok || !data.success) {
                    alert(data.message || "Could not submit report.");
                    return;
                }
                document.getElementById("reportModal").classList.remove("open");
                abuseForm.reset();
                loadReports();
                alert(data.message);
            });
        });
    }

    // Initial load + periodic refresh of sidebar lists
    loadConversations();
    loadRequests();
    loadDiscover();
    loadReports();
    setInterval(() => {
        loadConversations();
        loadRequests();
    }, 15000);
})();
