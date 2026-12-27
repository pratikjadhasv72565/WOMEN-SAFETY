document.addEventListener("DOMContentLoaded", function () {
    const checkinForm = document.getElementById("checkinForm");
    const startButton = document.getElementById("startCheckin");
    const contactSelect = document.getElementById("contactSelect");
    const contactInput = document.getElementById("contact");

    if (contactSelect && contactInput) {
        contactSelect.addEventListener("change", function () {
            const opt = contactSelect.options[contactSelect.selectedIndex];
            if (opt && opt.dataset && opt.dataset.name) {
                contactInput.value = opt.dataset.name;
            }
        });
    }

    if (checkinForm && startButton) {
        checkinForm.addEventListener("submit", function (e) {
            if (contactInput && !contactInput.value.trim()) {
                e.preventDefault();
                alert("Please enter or select a trusted contact name.");
                contactInput.focus();
                return;
            }
            startButton.disabled = true;
            startButton.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Starting Check-In...';
        });
    }

    // Live server-synced countdown timer
    const countdownBox = document.getElementById("countdownBox");
    if (countdownBox && countdownBox.dataset.expiresAt) {
        const expiresAtMs = Date.parse(countdownBox.dataset.expiresAt);
        const statusTitle = document.getElementById("statusTitle");
        const statusBadge = document.getElementById("statusBadge");

        function formatRemaining(totalSec) {
            const hrs = Math.floor(totalSec / 3600);
            const mins = Math.floor((totalSec % 3600) / 60);
            const secs = totalSec % 60;
            const pad = (n) => String(n).padStart(2, "0");
            return hrs > 0 ? `${pad(hrs)}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
        }

        function tick() {
            const remaining = Math.max(0, Math.floor((expiresAtMs - Date.now()) / 1000));
            countdownBox.textContent = remaining > 0 ? formatRemaining(remaining) : "EXPIRED";
            if (remaining <= 0) {
                countdownBox.style.background = "#fee2e2";
                countdownBox.style.color = "#b91c1c";
                if (statusTitle) statusTitle.textContent = "Check-In Expired";
                if (statusBadge) {
                    statusBadge.style.background = "#fee2e2";
                    statusBadge.style.color = "#b91c1c";
                    statusBadge.textContent = "Expired — refresh to update";
                }
                return true;
            }
            return false;
        }

        if (!tick()) {
            const intervalId = setInterval(function () {
                if (tick()) clearInterval(intervalId);
            }, 1000);
        }
    }
});

function focusDuration() {
    const element = document.getElementById("duration");
    if (element) {
        element.scrollIntoView({ behavior: "smooth", block: "center" });
        element.focus();
    }
}

function focusContact() {
    const element = document.getElementById("contact");
    if (element) {
        element.scrollIntoView({ behavior: "smooth", block: "center" });
        element.focus();
    }
}
