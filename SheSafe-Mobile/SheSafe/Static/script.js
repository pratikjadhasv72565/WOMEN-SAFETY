function toggleMenu() {
    const nav = document.getElementById("navMenu");
    if (nav) {
        nav.classList.toggle("open");
    }
}

document.querySelectorAll("#navMenu a").forEach(function (link) {
    link.addEventListener("click", function () {
        const nav = document.getElementById("navMenu");
        if (nav) {
            nav.classList.remove("open");
        }
    });
});

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== "") {
        const cookies = document.cookie.split(";");
        for (let cookie of cookies) {
            cookie = cookie.trim();
            if (cookie.startsWith(name + "=")) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function generateRequestId() {
    return "web-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
}

// Guard against duplicate accidental SOS submissions while a request is in flight
let sosRequestInFlight = false;

function openSOS() {
    const modal = document.getElementById("sosModal");
    const modalBox = document.getElementById("sosModalBox");

    if (modal) modal.classList.add("show");
    if (!modalBox) return;

    const isAuthenticated = modalBox.dataset.authenticated === "true";
    const hasContact = modalBox.dataset.hasContact === "true";
    const contactId = modalBox.dataset.contactId || "";
    const smsBtn = document.getElementById("sosPrimarySmsBtn");

    function setStatus(msg) {
        const el = document.getElementById("sosStatusText");
        if (el) el.textContent = msg;
    }

    if (!isAuthenticated) {
        setStatus("Sign in to log an SOS alert. For immediate danger, call 112 or 181 below.");
        return;
    }

    if (sosRequestInFlight) {
        return;
    }
    sosRequestInFlight = true;

    const requestId = generateRequestId();
    setStatus("Requesting your GPS location (optional) and logging SOS...");

    function postSOS(lat, lng, accuracy) {
        const csrfToken = getCookie("csrftoken");
        const form = new FormData();
        form.append("client_request_id", requestId);
        if (contactId) form.append("contact_id", contactId);
        if (lat !== null && lat !== undefined && lng !== null && lng !== undefined) {
            form.append("latitude", lat);
            form.append("longitude", lng);
            if (accuracy !== null && accuracy !== undefined) {
                form.append("accuracy", accuracy);
            }
        }
        return fetch("/contacts/sos/", {
            method: "POST",
            headers: {
                "X-CSRFToken": csrfToken || "",
                "X-Requested-With": "XMLHttpRequest",
            },
            credentials: "same-origin",
            body: form,
        }).then(function (r) {
            return r.json().then(function (data) {
                return { ok: r.ok, status: r.status, data: data };
            });
        });
    }

    function applyResult(res, withLocation) {
        sosRequestInFlight = false;
        if (!res.ok || !res.data || !res.data.success) {
            setStatus((res.data && res.data.message) || "Could not log SOS alert on server. You can still call or SMS directly below.");
            return;
        }
        const data = res.data;
        if (smsBtn && data.sms_url) {
            smsBtn.href = data.sms_url;
            const span = smsBtn.querySelector("span");
            if (span) {
                span.textContent = withLocation
                    ? "Open SMS with Location (Tap Send to Deliver)"
                    : "Open SMS Draft (No GPS — Tap Send)";
            }
        }
        if (withLocation) {
            setStatus("SOS logged with GPS coordinates. Tap Open SMS to draft a message (opening SMS does NOT confirm delivery), or tap Call.");
        } else if (hasContact) {
            setStatus("SOS logged (GPS unavailable). Tap Open SMS to draft a message without location, or tap Call.");
        } else {
            setStatus("SOS logged. No trusted contact saved — use 112 or 181 below to call emergency services.");
        }
    }

    function handleFailure() {
        sosRequestInFlight = false;
        setStatus("Network error while logging SOS. Use the direct Call/SMS buttons below.");
    }

    // Single request path: try GPS with a short timeout; fire POST exactly once.
    if (!navigator.geolocation) {
        postSOS(null, null, null)
            .then(function (res) { applyResult(res, false); })
            .catch(handleFailure);
        return;
    }

    let settled = false;
    const timer = setTimeout(function () {
        if (settled) return;
        settled = true;
        setStatus("Location timed out. Logging SOS without GPS...");
        postSOS(null, null, null)
            .then(function (res) { applyResult(res, false); })
            .catch(handleFailure);
    }, 4500);

    navigator.geolocation.getCurrentPosition(
        function (pos) {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            setStatus("GPS location retrieved. Logging SOS...");
            postSOS(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy)
                .then(function (res) { applyResult(res, true); })
                .catch(handleFailure);
        },
        function () {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            setStatus("Location permission denied or unavailable. Logging SOS without GPS...");
            postSOS(null, null, null)
                .then(function (res) { applyResult(res, false); })
                .catch(handleFailure);
        },
        { enableHighAccuracy: true, timeout: 4500, maximumAge: 0 }
    );
}

function escapeHTML(value) {
    const div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
}

function closeSOS() {
    const modal = document.getElementById("sosModal");
    if (modal) {
        modal.classList.remove("show");
    }
}

const sosModal = document.getElementById("sosModal");
if (sosModal) {
    sosModal.addEventListener("click", function (event) {
        if (event.target === sosModal) {
            closeSOS();
        }
    });
}

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeSOS();
    }
});

const themeBtn = document.getElementById("themeBtn");
if (themeBtn) {
    themeBtn.addEventListener("click", function () {
        document.body.classList.toggle("dark");
        const icon = themeBtn.querySelector("i");
        if (!icon) return;

        if (document.body.classList.contains("dark")) {
            icon.classList.remove("fa-moon");
            icon.classList.add("fa-sun");
            localStorage.setItem("theme", "dark");
        } else {
            icon.classList.remove("fa-sun");
            icon.classList.add("fa-moon");
            localStorage.setItem("theme", "light");
        }
    });

    if (localStorage.getItem("theme") === "dark") {
        document.body.classList.add("dark");
        const icon = themeBtn.querySelector("i");
        if (icon) {
            icon.classList.remove("fa-moon");
            icon.classList.add("fa-sun");
        }
    }
}

const sections = document.querySelectorAll("section[id]");
const navLinks = document.querySelectorAll("#navMenu a");

window.addEventListener("scroll", function () {
    let current = "";
    sections.forEach(function (section) {
        const sectionTop = section.offsetTop - 150;
        if (window.scrollY >= sectionTop) {
            current = section.getAttribute("id");
        }
    });

    navLinks.forEach(function (link) {
        link.classList.remove("active");
        if (current && link.getAttribute("href") === "#" + current) {
            link.classList.add("active");
        }
    });
});

function handleEmergencyCall(number, service) {
    const notification = document.getElementById("emergencyNotification");
    const title = document.getElementById("notificationTitle");
    const message = document.getElementById("notificationMessage");
    const locationLink = document.getElementById("locationLink");

    if (!notification) {
        window.location.href = "tel:" + number;
        return;
    }

    notification.classList.add("show");
    if (title) title.textContent = service;
    if (message) message.textContent = "Requesting your location permission so you can read it to the operator...";
    if (locationLink) locationLink.style.display = "none";

    if (!navigator.geolocation) {
        if (message) message.textContent = "Location is not supported in this browser. Opening phone dialer for " + number + ".";
        setTimeout(function () { window.location.href = "tel:" + number; }, 600);
        return;
    }

    navigator.geolocation.getCurrentPosition(
        function (position) {
            const mapsURL = "https://www.google.com/maps?q=" + position.coords.latitude + "," + position.coords.longitude;
            if (locationLink) {
                locationLink.href = mapsURL;
                locationLink.style.display = "inline-flex";
            }
            if (message) message.textContent = "Location retrieved. Opening phone dialer for " + number + ".";
            setTimeout(function () { window.location.href = "tel:" + number; }, 500);
        },
        function () {
            if (message) message.textContent = "Location unavailable or denied. Opening phone dialer for " + number + ".";
            setTimeout(function () { window.location.href = "tel:" + number; }, 600);
        },
        { enableHighAccuracy: true, timeout: 6000, maximumAge: 0 }
    );
}

function closeEmergencyNotification() {
    const notification = document.getElementById("emergencyNotification");
    if (notification) {
        notification.classList.remove("show");
    }
}
