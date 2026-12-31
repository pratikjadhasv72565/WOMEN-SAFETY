/* Interactive Women Safety Intelligence Map (Leaflet.js + OpenStreetMap + OSRM) */
(function () {
    const RISK_COLOR = {
        high: "#ef4444",
        moderate: "#f97316",
        low: "#22c55e",
    };

    const map = L.map("safetyMap").setView([20.5937, 78.9629], 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18,
        attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const zonesLayer = L.layerGroup().addTo(map);
    const alertsLayer = L.layerGroup().addTo(map);
    const servicesLayer = L.layerGroup().addTo(map);
    const routesLayer = L.layerGroup().addTo(map);

    const yearSelect = document.getElementById("yearFilter");
    const catSelect = document.getElementById("categoryFilter");
    const unavailableBanner = document.getElementById("unavailableBanner");
    const lastUpdatedLabel = document.getElementById("lastUpdatedLabel");

    function escapeHtml(s) {
        const div = document.createElement("div");
        div.textContent = s == null ? "" : String(s);
        return div.innerHTML;
    }

    // Panel tabs
    document.querySelectorAll(".panel-tab").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll(".panel-tab").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
            btn.classList.add("active");
            const pane = document.getElementById(btn.dataset.target);
            if (pane) pane.classList.add("active");
        });
    });

    function activateTab(id) {
        const btn = document.querySelector(`.panel-tab[data-target="${id}"]`);
        if (btn) btn.click();
    }

    function loadZones() {
        const year = yearSelect.value;
        const cat = catSelect.value;
        const url = `/api/intelligence/zones/?year=${encodeURIComponent(year)}&category=${encodeURIComponent(cat)}`;
        fetch(url)
            .then((r) => r.json())
            .then((data) => {
                zonesLayer.clearLayers();
                if (data.year_unavailable) {
                    unavailableBanner.textContent =
                        `Official NCRB data for ${year} is not yet published in this portal. Showing zone boundaries only — no fabricated statistics are displayed.`;
                    unavailableBanner.classList.add("show");
                } else {
                    unavailableBanner.classList.remove("show");
                }

                (data.zones || []).forEach((z) => {
                    const color = RISK_COLOR[z.risk_level] || "#f97316";
                    const circle = L.circle([z.latitude, z.longitude], {
                        color,
                        fillColor: color,
                        fillOpacity: 0.25,
                        weight: 2,
                        radius: z.radius_meters || 120000,
                    }).addTo(zonesLayer);

                    const casesText =
                        z.reported_cases != null
                            ? z.reported_cases.toLocaleString()
                            : "Data unavailable for selected filter";

                    circle.bindTooltip(`${z.name}: ${casesText}`, { sticky: true });
                    circle.on("click", () => {
                        showZonePanel(z, casesText);
                        loadNearbyServices(z.latitude, z.longitude, z.name);
                    });
                });
            })
            .catch(() => {});
    }

    function showZonePanel(z, casesText) {
        activateTab("tabInfo");
        const box = document.getElementById("selectedAreaBox");
        const riskClass =
            z.risk_level === "high" ? "risk-high" : z.risk_level === "low" ? "risk-low" : "risk-moderate";
        const warningHtml =
            z.risk_level === "high"
                ? `<div style="margin-top:8px;padding:8px 10px;border-radius:8px;background:#fee2e2;color:#991b1b;font-size:12px;font-weight:700;">
                    <i class="fa-solid fa-triangle-exclamation"></i> Comparatively high reported incident volume in available official data. Exercise extra precaution.
                   </div>`
                : "";

        box.innerHTML = `
            <span class="risk-pill ${riskClass}">${escapeHtml(z.risk_level)} activity</span>
            <h3 style="margin-top:8px;">${escapeHtml(z.name)} (${escapeHtml(z.geo_level_label)})</h3>
            <p><strong>Reported Incidents:</strong> ${escapeHtml(casesText)}</p>
            <p><strong>Historical Period:</strong> ${escapeHtml(z.reporting_period || "2016–2023")}</p>
            <p><strong>Verified Recent Alerts:</strong> ${escapeHtml(z.verified_alerts_count)}</p>
            <p><strong>Source:</strong> ${escapeHtml(z.source_note)}</p>
            ${warningHtml}
            <hr style="border:none;border-top:1px solid #eee6f2;margin:10px 0;">
            <p><strong>Safety Recommendations:</strong><br>${escapeHtml(z.safety_recommendations)}</p>
        `;
    }

    function loadAlerts() {
        fetch("/api/intelligence/alerts/?status=all_public")
            .then((r) => r.json())
            .then((data) => {
                alertsLayer.clearLayers();
                if (data.last_updated && lastUpdatedLabel) {
                    const dt = new Date(data.last_updated);
                    lastUpdatedLabel.textContent = "Last updated: " + dt.toLocaleString();
                }

                const listEl = document.getElementById("alertsList");
                const alerts = data.alerts || [];
                if (alerts.length === 0) {
                    listEl.innerHTML = `
                        <div class="info-box">
                            <p>No verified or pending community alerts right now. Remember: absence of reports does not guarantee an area is completely safe.</p>
                        </div>`;
                    return;
                }

                listEl.innerHTML = alerts
                    .map((a) => {
                        const badgeClass = a.is_verified ? "risk-verified" : "risk-pending";
                        const badgeText = a.is_verified ? "Verified Alert" : "Pending Verification";
                        return `
                            <div class="alert-card">
                                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                                    <span class="risk-pill ${badgeClass}">${badgeText}</span>
                                    <small>${escapeHtml(a.incident_date || "")}</small>
                                </div>
                                <strong>${escapeHtml(a.general_location)}</strong>
                                <small>${escapeHtml(a.category_name)}</small>
                                <p>${escapeHtml(a.description)}</p>
                            </div>`;
                    })
                    .join("");

                alerts.forEach((a) => {
                    if (a.latitude == null || a.longitude == null) return;
                    const color = a.is_verified ? "#ef4444" : "#eab308";
                    L.circleMarker([a.latitude, a.longitude], {
                        radius: a.is_verified ? 9 : 7,
                        color: "#1f2937",
                        weight: 1.5,
                        fillColor: color,
                        fillOpacity: 0.9,
                    })
                        .bindPopup(
                            `<strong>${escapeHtml(a.is_verified ? "VERIFIED ALERT" : "UNVERIFIED REPORT (Pending Review)")}</strong><br>
                             ${escapeHtml(a.general_location)}<br>
                             <em>${escapeHtml(a.category_name)}</em><br>
                             ${escapeHtml(a.description)}`
                        )
                        .addTo(alertsLayer);
                });
            })
            .catch(() => {});
    }

    function loadNearbyServices(lat, lng, label) {
        const listBox = document.getElementById("servicesList");
        listBox.innerHTML = `<p style="font-size:12.5px;color:#645e6d;">Searching nearby police stations &amp; hospitals around ${escapeHtml(label)}...</p>`;
        fetch(`/api/intelligence/services/?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}&radius=8000`)
            .then((r) => r.json())
            .then((data) => {
                servicesLayer.clearLayers();
                const items = data.services || [];
                if (!items.length) {
                    listBox.innerHTML = `<p style="font-size:12.5px;color:#645e6d;">No nearby mapped services returned. Use official helplines: <strong>112</strong>, <strong>181</strong>, <strong>100</strong>.</p>`;
                    return;
                }
                items.slice(0, 12).forEach((s) => {
                    L.circleMarker([s.latitude, s.longitude], {
                        radius: 7,
                        color: "#1e3a8a",
                        weight: 1.5,
                        fillColor: "#2563eb",
                        fillOpacity: 0.9,
                    })
                        .bindPopup(`<strong>${escapeHtml(s.name)}</strong><br>${escapeHtml(s.service_type)}<br>Phone: ${escapeHtml(s.phone)}`)
                        .addTo(servicesLayer);
                });
                listBox.innerHTML =
                    `<small style="color:#645e6d;display:block;margin-bottom:6px;">Source: ${escapeHtml(data.source)}</small>` +
                    items
                        .slice(0, 10)
                        .map(
                            (s) => `
                            <div class="service-item">
                                <div>
                                    <strong>${escapeHtml(s.name)}</strong><br>
                                    <small style="color:#645e6d;">${escapeHtml(s.service_type)} &bull; ${escapeHtml(s.distance_km)} km</small>
                                </div>
                                <a class="service-call" href="tel:${escapeHtml(s.phone)}"><i class="fa-solid fa-phone"></i> ${escapeHtml(s.phone)}</a>
                            </div>`
                        )
                        .join("");
            })
            .catch(() => {
                listBox.innerHTML = `<p style="font-size:12.5px;color:#b91c1c;">Could not fetch live nearby services. Call 112 / 181 directly.</p>`;
            });
    }

    // Location search via free OpenStreetMap Nominatim
    function geocode(query) {
        const url = `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(query + ", India")}`;
        return fetch(url, { headers: { Accept: "application/json" } })
            .then((r) => r.json())
            .then((arr) => (arr && arr[0] ? { lat: parseFloat(arr[0].lat), lng: parseFloat(arr[0].lon), name: arr[0].display_name } : null));
    }

    const searchBtn = document.getElementById("searchBtn");
    const searchInput = document.getElementById("locationSearch");
    if (searchBtn && searchInput) {
        searchBtn.addEventListener("click", () => {
            const q = searchInput.value.trim();
            if (!q) return;
            geocode(q).then((res) => {
                if (!res) {
                    alert("Location not found. Try a city or district name (e.g., Pune, Mumbai, Nagpur).");
                    return;
                }
                map.setView([res.lat, res.lng], 12);
                loadNearbyServices(res.lat, res.lng, q);
                activateTab("tabInfo");
            });
        });
    }

    // Safer Route Comparison
    const compareBtn = document.getElementById("compareRouteBtn");
    if (compareBtn) {
        compareBtn.addEventListener("click", async () => {
            const sText = document.getElementById("routeStart").value.trim();
            const eText = document.getElementById("routeEnd").value.trim();
            const resBox = document.getElementById("routeResults");
            if (!sText || !eText) {
                resBox.innerHTML = `<p style="color:#b91c1c;font-size:12.5px;">Please enter both start and destination locations.</p>`;
                return;
            }
            resBox.innerHTML = `<p style="font-size:12.5px;color:#645e6d;">Finding alternative routes...</p>`;
            const [sGeo, eGeo] = await Promise.all([geocode(sText), geocode(eText)]);
            if (!sGeo || !eGeo) {
                resBox.innerHTML = `<p style="color:#b91c1c;font-size:12.5px;">Could not geocode start or destination.</p>`;
                return;
            }
            fetch(`/api/intelligence/route-safety/?start_lat=${sGeo.lat}&start_lng=${sGeo.lng}&end_lat=${eGeo.lat}&end_lng=${eGeo.lng}`)
                .then((r) => r.json())
                .then((data) => {
                    routesLayer.clearLayers();
                    if (!data.success || !data.routes || !data.routes.length) {
                        resBox.innerHTML = `<p style="color:#b91c1c;font-size:12.5px;">${escapeHtml(data.message || "No routes returned.")}</p>`;
                        return;
                    }
                    const colors = ["#7c3aed", "#0d9488", "#f97316"];
                    let bounds = null;
                    data.routes.forEach((rt, i) => {
                        const layer = L.geoJSON(rt.geometry, {
                            style: { color: colors[i % colors.length], weight: i === 0 ? 5 : 4, opacity: 0.85 },
                        }).addTo(routesLayer);
                        bounds = bounds ? bounds.extend(layer.getBounds()) : layer.getBounds();
                    });
                    if (bounds) map.fitBounds(bounds, { padding: [30, 30] });

                    resBox.innerHTML =
                        data.routes
                            .map(
                                (rt, i) => `
                                <div class="route-card" style="border-left:4px solid ${colors[i % colors.length]};">
                                    <strong>Route ${rt.index}</strong> &bull; ${rt.distance_km} km &bull; ~${rt.duration_min} min<br>
                                    <small>Verified portal alerts within 1 km: <strong>${rt.nearby_verified_alerts}</strong></small>
                                </div>`
                            )
                            .join("") +
                        `<p style="font-size:11.5px;color:#92400e;margin-top:8px;">${escapeHtml(data.disclaimer)}</p>`;
                })
                .catch(() => {
                    resBox.innerHTML = `<p style="color:#b91c1c;font-size:12.5px;">Routing service unavailable right now.</p>`;
                });
        });
    }

    // Report Unsafe Location Modal
    const modal = document.getElementById("reportAlertModal");
    const openBtn = document.getElementById("openReportModalBtn");
    const closeBtn = document.getElementById("closeReportModalBtn");
    if (openBtn && modal) openBtn.addEventListener("click", () => modal.classList.add("open"));
    if (closeBtn && modal) closeBtn.addEventListener("click", () => modal.classList.remove("open"));

    map.on("click", (e) => {
        const latInput = document.getElementById("alertLat");
        const lngInput = document.getElementById("alertLng");
        if (modal && modal.classList.contains("open") && latInput && lngInput) {
            latInput.value = e.latlng.lat.toFixed(6);
            lngInput.value = e.latlng.lng.toFixed(6);
        }
    });

    const alertForm = document.getElementById("alertSubmitForm");
    if (alertForm) {
        alertForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const msgBox = document.getElementById("alertFormMsg");
            msgBox.className = "form-msg";
            const payload = {
                category: document.getElementById("alertCategory").value,
                general_location: document.getElementById("alertLocation").value,
                state: document.getElementById("alertState").value,
                district: document.getElementById("alertDistrict").value,
                incident_date: document.getElementById("alertDate").value,
                incident_time: document.getElementById("alertTime").value,
                severity: document.getElementById("alertSeverity").value,
                description: document.getElementById("alertDesc").value,
                latitude: document.getElementById("alertLat").value || null,
                longitude: document.getElementById("alertLng").value || null,
            };
            fetch("/api/intelligence/alerts/", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(payload),
            })
                .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
                .then(({ ok, d }) => {
                    if (!ok || !d.success) {
                        msgBox.className = "form-msg err";
                        msgBox.textContent = d.message || "Could not submit report.";
                        return;
                    }
                    msgBox.className = "form-msg ok";
                    msgBox.textContent = d.message;
                    alertForm.reset();
                    loadAlerts();
                })
                .catch(() => {
                    msgBox.className = "form-msg err";
                    msgBox.textContent = "Network error submitting report.";
                });
        });
    }

    // Filters & periodic live polling (every 30s)
    yearSelect.addEventListener("change", loadZones);
    catSelect.addEventListener("change", loadZones);

    loadZones();
    loadAlerts();
    setInterval(loadAlerts, 30000);
})();
