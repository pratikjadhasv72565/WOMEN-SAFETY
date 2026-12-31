/* Historical Crime Data Dashboard (Chart.js) */
(function () {
    const scopeEl = document.getElementById("dashScope");
    const stateEl = document.getElementById("dashState");
    const yearEl = document.getElementById("dashYear");
    const catEl = document.getElementById("dashCategory");
    const unavailBanner = document.getElementById("dashUnavailableBanner");

    let trendChart = null;
    let categoryChart = null;
    let stateChart = null;

    function escapeHtml(s) {
        const d = document.createElement("div");
        d.textContent = s == null ? "" : String(s);
        return d.innerHTML;
    }

    function toggleStateDropdown() {
        stateEl.style.display = scopeEl.value === "state" ? "inline-block" : "none";
    }

    function loadDashboard() {
        toggleStateDropdown();
        const params = new URLSearchParams({
            scope: scopeEl.value,
            year: yearEl.value,
            category: catEl.value,
        });
        if (scopeEl.value === "state") {
            params.set("state", stateEl.value);
        }

        fetch(`/api/intelligence/summary/?${params.toString()}`)
            .then((r) => r.json())
            .then((data) => {
                if (!data.success) return;

                if (data.year_unavailable) {
                    unavailBanner.textContent = data.unavailable_message;
                    unavailBanner.classList.add("show");
                } else {
                    unavailBanner.classList.remove("show");
                }

                document.getElementById("kpiTotal").textContent =
                    data.latest_total != null ? data.latest_total.toLocaleString() : "Unavailable";
                document.getElementById("kpiYearNote").textContent =
                    `${data.scope.toUpperCase()} scope • Reporting year ${data.comparison_year}`;

                if (data.available_years && data.available_years.length) {
                    const minY = Math.min(...data.available_years);
                    const maxY = Math.max(...data.available_years);
                    document.getElementById("kpiYearsRange").textContent = `${minY}–${maxY}`;
                }

                renderTrend(data.yearly_trend || []);
                renderCategories(data.category_breakdown || []);
                renderStates(data.state_comparison || []);
                renderTable(data.records || []);
            })
            .catch(() => {});
    }

    function renderTrend(rows) {
        const ctx = document.getElementById("trendChart").getContext("2d");
        if (trendChart) trendChart.destroy();
        trendChart = new Chart(ctx, {
            type: "line",
            data: {
                labels: rows.map((r) => r.year),
                datasets: [{
                    label: "Registered Cases",
                    data: rows.map((r) => r.total_cases),
                    borderColor: "#7c3aed",
                    backgroundColor: "rgba(124, 58, 237, 0.14)",
                    fill: true,
                    tension: 0.3,
                }],
            },
            options: { responsive: true, maintainAspectRatio: false },
        });
    }

    function renderCategories(rows) {
        const ctx = document.getElementById("categoryChart").getContext("2d");
        if (categoryChart) categoryChart.destroy();
        categoryChart = new Chart(ctx, {
            type: "bar",
            data: {
                labels: rows.map((r) => r.category),
                datasets: [{
                    label: "Reported Cases",
                    data: rows.map((r) => r.total_cases),
                    backgroundColor: "#9333ea",
                    borderRadius: 6,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: "y",
            },
        });
    }

    function renderStates(rows) {
        const ctx = document.getElementById("stateChart").getContext("2d");
        if (stateChart) stateChart.destroy();
        stateChart = new Chart(ctx, {
            type: "bar",
            data: {
                labels: rows.map((r) => r.state),
                datasets: [{
                    label: "Total Crimes Against Women (State-level)",
                    data: rows.map((r) => r.total_cases),
                    backgroundColor: "#ef4444",
                    borderRadius: 6,
                }],
            },
            options: { responsive: true, maintainAspectRatio: false },
        });
    }

    function renderTable(records) {
        const tbody = document.getElementById("recordsBody");
        if (!records.length) {
            tbody.innerHTML = `<tr><td colspan="7" style="color:#645e6d;">No official records match the selected filters.</td></tr>`;
            return;
        }
        tbody.innerHTML = records
            .map((r) => `
                <tr>
                    <td><strong>${escapeHtml(r.year)}</strong></td>
                    <td>${escapeHtml(r.geo_level_label)}</td>
                    <td>${escapeHtml(r.district ? r.district + ", " + r.state : r.state)}</td>
                    <td>${escapeHtml(r.category_name)}</td>
                    <td><strong>${Number(r.reported_cases).toLocaleString()}</strong></td>
                    <td>${r.rate_per_lakh != null ? escapeHtml(r.rate_per_lakh) : "—"}</td>
                    <td>${escapeHtml(r.source)} (${escapeHtml(r.reporting_period)})</td>
                </tr>`)
            .join("");
    }

    [scopeEl, stateEl, yearEl, catEl].forEach((el) => {
        if (el) el.addEventListener("change", loadDashboard);
    });

    loadDashboard();
})();
