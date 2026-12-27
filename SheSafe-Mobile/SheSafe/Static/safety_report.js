document.addEventListener("DOMContentLoaded", function () {
    const reportForm = document.getElementById("reportForm");
    const description = document.getElementById("description");
    const charCount = document.getElementById("charCount");
    const evidence = document.getElementById("evidence");
    const fileName = document.getElementById("fileName");
    const fileError = document.getElementById("fileError");
    const incidentDate = document.getElementById("incident_date");

    const MAX_FILE_SIZE = 5 * 1024 * 1024;
    const ALLOWED_EXTS = [".jpg", ".jpeg", ".png", ".webp", ".pdf", ".txt"];

    if (incidentDate) {
        const today = new Date().toISOString().split("T")[0];
        incidentDate.setAttribute("max", today);
    }

    function updateCount() {
        if (!description || !charCount) return;
        if (description.value.length > 1000) {
            description.value = description.value.substring(0, 1000);
        }
        charCount.textContent = description.value.length;
    }

    if (description) {
        updateCount();
        description.addEventListener("input", updateCount);
    }

    if (evidence) {
        evidence.addEventListener("change", function () {
            if (fileError) fileError.textContent = "";
            if (this.files && this.files.length > 0) {
                const file = this.files[0];
                const lower = file.name.toLowerCase();
                const dot = lower.lastIndexOf(".");
                const ext = dot >= 0 ? lower.slice(dot) : "";
                if (!ALLOWED_EXTS.includes(ext)) {
                    if (fileError) fileError.textContent = "Unsupported file type. Allowed: JPG, PNG, WEBP, PDF, TXT.";
                    this.value = "";
                    if (fileName) fileName.textContent = "";
                    return;
                }
                if (file.size > MAX_FILE_SIZE) {
                    if (fileError) fileError.textContent = "File exceeds maximum size of 5 MB.";
                    this.value = "";
                    if (fileName) fileName.textContent = "";
                    return;
                }
                if (fileName) {
                    const sizeKb = Math.max(1, Math.round(file.size / 1024));
                    fileName.textContent = "Selected: " + file.name + " (" + sizeKb + " KB)";
                }
            } else if (fileName) {
                fileName.textContent = "";
            }
        });
    }

    if (reportForm) {
        reportForm.addEventListener("submit", function () {
            const submitButton = reportForm.querySelector(".submit-btn");
            if (submitButton) {
                submitButton.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Submitting...';
                submitButton.disabled = true;
            }
        });
    }
});
