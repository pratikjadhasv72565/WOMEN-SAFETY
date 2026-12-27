document.addEventListener("DOMContentLoaded", function () {
    const alertButtons = document.querySelectorAll(".alert-btn, .location-btn");
    const editButtons = document.querySelectorAll(".edit-btn");

    const alertModal = document.getElementById("alertModal");
    const closeAlert = document.getElementById("closeAlert");
    const alertMessage = document.getElementById("alertMessage");
    const sendAlertBtn = document.getElementById("sendAlertBtn");
    const mapBtn = document.getElementById("mapBtn");
    const progressBar = document.getElementById("progressBar");

    const editModal = document.getElementById("editContactModal");
    const closeEditModal = document.getElementById("closeEditModal");
    const editForm = document.getElementById("editContactForm");

    let sosInFlight = false;

    alertButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            const contact = {
                id: button.dataset.id || "",
                name: button.dataset.name || "Trusted Contact",
                phone: button.dataset.phone || "",
            };
            openEmergencyAlert(contact);
        });
    });

    editButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            if (!editModal || !editForm) return;
            const id = button.dataset.id;
            editForm.action = "/contacts/edit/" + encodeURIComponent(id) + "/";
            const nameEl = document.getElementById("editName");
            const phoneEl = document.getElementById("editPhone");
            const relEl = document.getElementById("editRelationship");
            const priEl = document.getElementById("editIsPrimary");
            if (nameEl) nameEl.value = button.dataset.name || "";
            if (phoneEl) phoneEl.value = button.dataset.phone || "";
            if (relEl) relEl.value = button.dataset.relationship || "other";
            if (priEl) priEl.checked = button.dataset.primary === "true";
            editModal.classList.add("active");
        });
    });

    if (closeEditModal && editModal) {
        closeEditModal.addEventListener("click", function () {
            editModal.classList.remove("active");
        });
        editModal.addEventListener("click", function (event) {
            if (event.target === editModal) {
                editModal.classList.remove("active");
            }
        });
    }

    function openEmergencyAlert(contact) {
        if (!alertModal || sosInFlight) return;
        sosInFlight = true;

        const requestId = "tc-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
        alertModal.classList.add("active");
        alertMessage.textContent = "Requesting GPS location (optional) and preparing alert for " + contact.name + "...";
        if (progressBar) progressBar.style.width = "40%";
        if (sendAlertBtn) sendAlertBtn.style.display = "none";
        if (mapBtn) mapBtn.style.display = "none";

        if (!navigator.geolocation) {
            sendSOSRequest(contact, requestId, null, null, null);
            return;
        }

        let settled = false;
        const timer = setTimeout(function () {
            if (settled) return;
            settled = true;
            sendSOSRequest(contact, requestId, null, null, null);
        }, 4000);

        navigator.geolocation.getCurrentPosition(
            function (position) {
                if (settled) return;
                settled = true;
                clearTimeout(timer);
                sendSOSRequest(
                    contact,
                    requestId,
                    position.coords.latitude,
                    position.coords.longitude,
                    position.coords.accuracy
                );
            },
            function () {
                if (settled) return;
                settled = true;
                clearTimeout(timer);
                sendSOSRequest(contact, requestId, null, null, null);
            },
            { enableHighAccuracy: true, timeout: 4000, maximumAge: 0 }
        );
    }

    function sendSOSRequest(contact, requestId, latitude, longitude, accuracy) {
        const csrfToken = getCSRFToken();
        const formData = new FormData();
        formData.append("contact_id", contact.id);
        formData.append("client_request_id", requestId);

        if (latitude !== null && longitude !== null && latitude !== undefined) {
            formData.append("latitude", latitude);
            formData.append("longitude", longitude);
            if (accuracy !== null && accuracy !== undefined) {
                formData.append("accuracy", accuracy);
            }
        }

        fetch("/contacts/sos/", {
            method: "POST",
            headers: {
                "X-CSRFToken": csrfToken,
                "X-Requested-With": "XMLHttpRequest",
            },
            credentials: "same-origin",
            body: formData,
        })
            .then(function (response) {
                return response.json().then(function (data) {
                    return { ok: response.ok, data: data };
                });
            })
            .then(function (res) {
                sosInFlight = false;
                const data = res.data;
                if (!res.ok || !data || !data.success) {
                    alertMessage.textContent = (data && data.message) || "Unable to prepare alert.";
                    return;
                }

                if (progressBar) progressBar.style.width = "100%";
                const locNote = data.location_available
                    ? "Live GPS coordinates included."
                    : "GPS location was unavailable — message has no map link.";
                alertMessage.innerHTML =
                    "SOS event logged for <strong>" +
                    escapeHTML(data.contact_name || contact.name) +
                    "</strong> (" +
                    escapeHTML(data.display_phone || data.phone) +
                    "). " +
                    escapeHTML(locNote) +
                    "<br><small style='color:#6b7280;'>Note: Opening the SMS composer does NOT send or confirm delivery. Please tap Send in your SMS app.</small>";

                if (sendAlertBtn) {
                    sendAlertBtn.href = data.sms_url || "sms:" + data.phone;
                    sendAlertBtn.style.display = "inline-flex";
                }
                if (mapBtn && data.map_url) {
                    mapBtn.href = data.map_url;
                    mapBtn.style.display = "inline-flex";
                }
            })
            .catch(function (error) {
                sosInFlight = false;
                console.error("SOS error:", error);
                alertMessage.textContent = "Could not reach server. You can still open your SMS app manually below.";
                if (sendAlertBtn && contact.phone) {
                    sendAlertBtn.style.display = "inline-flex";
                    sendAlertBtn.href = "sms:" + contact.phone + "?body=" + encodeURIComponent("Emergency! Please help me.");
                }
            });
    }

    function escapeHTML(str) {
        if (!str) return "";
        const div = document.createElement("div");
        div.textContent = String(str);
        return div.innerHTML;
    }

    if (closeAlert && alertModal) {
        closeAlert.addEventListener("click", function () {
            alertModal.classList.remove("active");
        });
        alertModal.addEventListener("click", function (event) {
            if (event.target === alertModal) {
                alertModal.classList.remove("active");
            }
        });
    }

    function getCSRFToken() {
        const cookieValue = document.cookie
            .split("; ")
            .find((row) => row.startsWith("csrftoken="));
        if (!cookieValue) return "";
        return decodeURIComponent(cookieValue.split("=")[1]);
    }
});
