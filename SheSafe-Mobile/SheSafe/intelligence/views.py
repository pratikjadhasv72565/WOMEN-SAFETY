from datetime import date, datetime, time, timedelta
import json
import math
import urllib.parse
import urllib.request

from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from SheSafe.auth_utils import api_auth_required
from SheSafe.validators import validate_coordinates
from .models import (
    CrimeCategory,
    EmergencyServiceLocation,
    HistoricalCrimeRecord,
    SafetyAlertReport,
    SafetyZone,
    VerificationAuditLog,
)

ALL_REPORTING_YEARS = list(range(2016, 2027))
DISCLAIMER_TEXT = (
    "Historical crime statistics cannot guarantee current safety. "
    "Green areas simply indicate no significant incidents in the currently loaded dataset — "
    "never assume any area is completely safe. District/state totals are aggregated figures, "
    "not exact street-level locations."
)


def _haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# Web Page Views
# ---------------------------------------------------------------------------

def safety_map_page(request):
    categories = CrimeCategory.objects.all()
    available_years = sorted(
        HistoricalCrimeRecord.objects.values_list("year", flat=True).distinct(),
        reverse=True,
    )
    return render(
        request,
        "safety_map.html",
        {
            "categories": categories,
            "all_years": list(reversed(ALL_REPORTING_YEARS)),
            "available_years": available_years,
            "disclaimer": DISCLAIMER_TEXT,
            "user_authenticated": request.user.is_authenticated,
        },
    )


def intelligence_dashboard_page(request):
    categories = CrimeCategory.objects.all()
    states = sorted(
        HistoricalCrimeRecord.objects.values_list("state", flat=True).distinct()
    )
    return render(
        request,
        "intelligence_dashboard.html",
        {
            "categories": categories,
            "states": states,
            "all_years": list(reversed(ALL_REPORTING_YEARS)),
            "disclaimer": DISCLAIMER_TEXT,
        },
    )


# ---------------------------------------------------------------------------
# Public & Authenticated JSON APIs
# ---------------------------------------------------------------------------

def api_categories(request):
    cats = [c.to_dict() for c in CrimeCategory.objects.all()]
    return JsonResponse({"success": True, "categories": cats})


def api_summary(request):
    """
    Historical Crime Summary API (strictly separates national vs state/district
    scopes so numbers with different geographical coverage are never silently mixed).
    """
    scope = request.GET.get("scope", "national").strip().lower()
    if scope not in {"national", "state", "district"}:
        scope = "national"

    year_param = request.GET.get("year", "").strip()
    state_param = request.GET.get("state", "").strip()
    category_slug = request.GET.get("category", "").strip()

    base_qs = HistoricalCrimeRecord.objects.select_related("category").filter(geo_level=scope)
    if state_param and scope != "national":
        base_qs = base_qs.filter(state__iexact=state_param)

    available_years = sorted(
        HistoricalCrimeRecord.objects.values_list("year", flat=True).distinct()
    )
    unavailable_years = [y for y in ALL_REPORTING_YEARS if y not in available_years]

    selected_year = None
    year_unavailable = False
    if year_param and year_param.lower() != "all":
        try:
            selected_year = int(year_param)
        except ValueError:
            return JsonResponse({"success": False, "message": "Invalid year parameter."}, status=400)
        if selected_year not in available_years:
            year_unavailable = True

    filtered_qs = base_qs
    if selected_year is not None:
        filtered_qs = filtered_qs.filter(year=selected_year)
    if category_slug and category_slug.lower() != "all":
        filtered_qs = filtered_qs.filter(category__slug=category_slug)

    # Trend across years (prefer Total category when category=='all' to avoid double counting sub-heads)
    trend_qs = base_qs
    if category_slug and category_slug.lower() != "all":
        trend_qs = trend_qs.filter(category__slug=category_slug)
    else:
        trend_qs = trend_qs.filter(category__slug="total-crimes-against-women")

    if scope == "state" and not state_param:
        trend_qs = trend_qs.filter(state__iexact="Maharashtra")

    yearly_trend = [
        {"year": row["year"], "total_cases": row["total"] or 0}
        for row in trend_qs.values("year").annotate(total=Sum("reported_cases")).order_by("year")
    ]

    # Category breakdown (excluding Total row so chart shows distinct sub-heads)
    cat_qs = HistoricalCrimeRecord.objects.select_related("category").exclude(
        category__slug="total-crimes-against-women"
    )
    if selected_year is not None:
        cat_qs = cat_qs.filter(year=selected_year)
    else:
        cat_qs = cat_qs.filter(year=2023)
    if scope == "national":
        cat_qs = cat_qs.filter(geo_level="national")
    elif state_param:
        cat_qs = cat_qs.filter(geo_level="state", state__iexact=state_param)

    category_breakdown = [
        {"category": row["category__name"], "slug": row["category__slug"], "total_cases": row["total"] or 0}
        for row in cat_qs.values("category__name", "category__slug")
        .annotate(total=Sum("reported_cases"))
        .order_by("-total")
    ]

    # State comparison (latest available year or selected year)
    comp_year = selected_year if selected_year is not None else (available_years[-1] if available_years else 2023)
    state_qs = HistoricalCrimeRecord.objects.filter(
        geo_level="state",
        year=comp_year,
        category__slug=(category_slug if (category_slug and category_slug.lower() != "all") else "total-crimes-against-women"),
    )
    state_comparison = [
        {"state": row["state"], "total_cases": row["total"] or 0}
        for row in state_qs.values("state").annotate(total=Sum("reported_cases")).order_by("-total")
    ]

    # KPI total for selected scope
    total_row = trend_qs.filter(year=comp_year).aggregate(total=Sum("reported_cases"))
    latest_total = total_row["total"]

    records = [r.to_dict() for r in filtered_qs.order_by("-year", "state", "category__sort_order")[:100]]
    sources = sorted(set(HistoricalCrimeRecord.objects.values_list("source", flat=True).distinct()))

    return JsonResponse({
        "success": True,
        "scope": scope,
        "selected_year": selected_year,
        "comparison_year": comp_year,
        "year_unavailable": year_unavailable,
        "unavailable_message": (
            f"Official published NCRB data for {selected_year} is not yet available in this portal. "
            "No placeholder or fabricated figures are displayed."
            if year_unavailable
            else ""
        ),
        "available_years": available_years,
        "unavailable_years": unavailable_years,
        "latest_total": latest_total,
        "yearly_trend": yearly_trend,
        "category_breakdown": category_breakdown,
        "state_comparison": state_comparison,
        "sources": sources,
        "records": records,
        "disclaimer": DISCLAIMER_TEXT,
    })


def api_zones(request):
    """Returns aggregated safety zones enriched with official totals and verified alert counts."""
    year_param = request.GET.get("year", "").strip()
    category_slug = request.GET.get("category", "").strip()

    available_years = sorted(
        HistoricalCrimeRecord.objects.values_list("year", flat=True).distinct()
    )
    selected_year = None
    year_unavailable = False
    if year_param and year_param.lower() != "all":
        try:
            selected_year = int(year_param)
        except ValueError:
            selected_year = None
        if selected_year and selected_year not in available_years:
            year_unavailable = True

    zones_data = []
    for zone in SafetyZone.objects.all():
        rec_qs = HistoricalCrimeRecord.objects.filter(
            state__iexact=zone.state,
            geo_level=zone.geo_level if zone.geo_level in {"national", "state", "district"} else "state",
        )
        if selected_year is not None:
            rec_qs = rec_qs.filter(year=selected_year)
        if category_slug and category_slug.lower() != "all":
            rec_qs = rec_qs.filter(category__slug=category_slug)
        else:
            rec_qs = rec_qs.filter(category__slug="total-crimes-against-women")

        total_cases = rec_qs.aggregate(total=Sum("reported_cases"))["total"]
        latest_rec = rec_qs.order_by("-year").first()

        verified_alerts_count = SafetyAlertReport.objects.filter(
            state__iexact=zone.state,
            status="verified",
        ).count()

        item = zone.to_dict()
        item.update({
            "reported_cases": total_cases,
            "latest_year": latest_rec.year if latest_rec else None,
            "rate_per_lakh": latest_rec.rate_per_lakh if latest_rec else None,
            "reporting_period": latest_rec.reporting_period if latest_rec else "2016–2023 (official)",
            "verified_alerts_count": verified_alerts_count,
            "year_unavailable": year_unavailable,
        })
        zones_data.append(item)

    return JsonResponse({
        "success": True,
        "zones": zones_data,
        "available_years": available_years,
        "selected_year": selected_year,
        "year_unavailable": year_unavailable,
        "disclaimer": DISCLAIMER_TEXT,
        "last_updated": timezone.now().isoformat(),
    })


@csrf_exempt
def api_alerts(request):
    """
    GET: Returns verified public safety alerts (+ reporter's own pending submissions if logged in).
         Never exposes reporter identities or unverified alerts as confirmed crimes.
    POST: Authenticated users (session or Bearer token) submit a new unsafe-location report.
          Always saved with status='pending' for admin verification.
    """
    if request.method == "GET":
        status_filter = request.GET.get("status", "verified").strip().lower()
        verified_qs = SafetyAlertReport.objects.select_related("category").filter(status="verified")

        if status_filter == "all_public":
            # Shows verified + pending clearly distinguished by status & is_verified flag
            pending_qs = SafetyAlertReport.objects.select_related("category").filter(status="pending")[:25]
            alerts = [a.to_public_dict() for a in verified_qs[:50]] + [a.to_public_dict() for a in pending_qs]
        else:
            alerts = [a.to_public_dict() for a in verified_qs[:50]]

        latest_alert = SafetyAlertReport.objects.filter(status__in=["verified", "pending"]).order_by("-updated_at").first()
        return JsonResponse({
            "success": True,
            "alerts": alerts,
            "verified_count": verified_qs.count(),
            "pending_count": SafetyAlertReport.objects.filter(status="pending").count(),
            "last_updated": (
                latest_alert.updated_at.isoformat() if latest_alert else timezone.now().isoformat()
            ),
            "notice": "Unverified community reports (YELLOW) are awaiting admin verification and are NOT confirmed crimes.",
        })

    if request.method == "POST":
        return _handle_submit_alert(request)

    return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)


@csrf_exempt
def _handle_submit_alert(request):
    from SheSafe.auth_utils import authenticate_api_request
    user = authenticate_api_request(request)
    if user is None:
        return JsonResponse(
            {"success": False, "message": "Please sign in to submit a safety alert report."},
            status=401,
        )

    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else request.POST
    except Exception:
        return JsonResponse({"success": False, "message": "Invalid JSON body."}, status=400)

    category_slug = str(data.get("category") or "").strip()
    general_location = str(data.get("general_location") or "").strip()
    state = str(data.get("state") or "Maharashtra").strip()[:100]
    district = str(data.get("district") or "").strip()[:100]
    title = str(data.get("title") or "").strip()[:140]
    description = str(data.get("description") or "").strip()
    severity = str(data.get("severity") or "moderate").strip().lower()
    if severity not in {"low", "moderate", "high"}:
        severity = "moderate"

    if not category_slug:
        return JsonResponse({"success": False, "message": "Please select a category."}, status=400)
    category = CrimeCategory.objects.filter(slug=category_slug).first()
    if category is None:
        return JsonResponse({"success": False, "message": "Invalid category selected."}, status=400)

    if len(general_location) < 3:
        return JsonResponse({"success": False, "message": "Please enter a general public location/landmark (min 3 characters)."}, status=400)
    if len(description) < 10 or len(description) > 1000:
        return JsonResponse({"success": False, "message": "Description must be between 10 and 1000 characters."}, status=400)

    try:
        incident_date = date.fromisoformat(str(data.get("incident_date") or "").strip())
        if incident_date > timezone.localdate():
            return JsonResponse({"success": False, "message": "Incident date cannot be in the future."}, status=400)
    except ValueError:
        return JsonResponse({"success": False, "message": "Invalid incident date (use YYYY-MM-DD)."}, status=400)

    try:
        raw_time = str(data.get("incident_time") or "").strip()
        incident_time = time.fromisoformat(raw_time) if raw_time else datetime.now().time().replace(microsecond=0)
    except ValueError:
        return JsonResponse({"success": False, "message": "Invalid incident time (use HH:MM)."}, status=400)

    has_coords, lat, lng, _, coord_err = validate_coordinates(data.get("latitude"), data.get("longitude"))
    if coord_err:
        return JsonResponse({"success": False, "message": coord_err}, status=400)

    # Prevent rapid duplicate submissions by same user for same location
    cutoff = timezone.now() - timedelta(minutes=10)
    dup = SafetyAlertReport.objects.filter(
        reporter=user,
        general_location__iexact=general_location,
        category=category,
        created_at__gte=cutoff,
    ).exists()
    if dup:
        return JsonResponse(
            {"success": False, "message": "A similar report for this location was already submitted recently and is awaiting review."},
            status=429,
        )

    alert = SafetyAlertReport.objects.create(
        reporter=user,
        anonymous_submission=True,
        category=category,
        title=title or f"{category.name} — {general_location}",
        general_location=general_location,
        state=state,
        district=district,
        latitude=lat if has_coords else None,
        longitude=lng if has_coords else None,
        incident_date=incident_date,
        incident_time=incident_time,
        description=description,
        severity=severity,
        status="pending",  # ALWAYS pending until admin verifies
    )
    VerificationAuditLog.objects.create(
        alert=alert,
        admin_user=None,
        action="submitted_pending_review",
        previous_status="",
        new_status="pending",
        notes="Community report submitted privately; awaiting admin verification.",
    )

    return JsonResponse(
        {
            "success": True,
            "message": "Report submitted privately! It is marked as 'Pending Verification' until reviewed by an administrator.",
            "alert": alert.to_public_dict(),
        },
        status=201,
    )


def api_nearby_services(request):
    """
    Fetch nearby police stations & hospitals using the free OpenStreetMap Overpass API
    (no paid API keys required). Falls back gracefully to stored public records if offline.
    """
    lat_raw = request.GET.get("lat")
    lng_raw = request.GET.get("lng")
    radius_raw = request.GET.get("radius", "5000")

    has_coords, lat, lng, _, err = validate_coordinates(lat_raw, lng_raw)
    if err or not has_coords:
        return JsonResponse({"success": False, "message": "Valid lat and lng parameters are required."}, status=400)

    try:
        radius = max(500, min(int(radius_raw), 15000))
    except ValueError:
        radius = 5000

    services = []
    source = "OpenStreetMap Overpass API"
    query = (
        f'[out:json][timeout:8];('
        f'node["amenity"="police"](around:{radius},{lat},{lng});'
        f'way["amenity"="police"](around:{radius},{lat},{lng});'
        f'node["amenity"="hospital"](around:{radius},{lat},{lng});'
        f'way["amenity"="hospital"](around:{radius},{lat},{lng});'
        f');out center 25;'
    )
    try:
        url = "https://overpass-api.de/api/interpreter?data=" + urllib.parse.quote(query)
        req = urllib.request.Request(url, headers={"User-Agent": "NariSurakshaPortal/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        for el in payload.get("elements", [])[:25]:
            tags = el.get("tags", {})
            el_lat = el.get("lat") or (el.get("center") or {}).get("lat")
            el_lng = el.get("lon") or (el.get("center") or {}).get("lon")
            if el_lat is None or el_lng is None:
                continue
            amenity = tags.get("amenity", "police")
            services.append({
                "name": tags.get("name") or ("Police Station" if amenity == "police" else "Hospital"),
                "service_type": "police" if amenity == "police" else "hospital",
                "phone": tags.get("phone") or tags.get("contact:phone") or ("100" if amenity == "police" else "108"),
                "latitude": el_lat,
                "longitude": el_lng,
                "distance_km": round(_haversine_km(lat, lng, el_lat, el_lng), 2),
                "source": "OpenStreetMap",
            })
        services.sort(key=lambda x: x["distance_km"])
    except Exception:
        source = "Saved Public Emergency Directory (live Overpass unreachable)"
        for s in EmergencyServiceLocation.objects.all():
            dist = _haversine_km(lat, lng, s.latitude, s.longitude)
            if dist <= 50:
                d = s.to_dict()
                d["distance_km"] = round(dist, 2)
                services.append(d)
        services.sort(key=lambda x: x["distance_km"])

    return JsonResponse({
        "success": True,
        "services": services,
        "source": source,
        "helplines": [
            {"number": "112", "name": "National Emergency"},
            {"number": "181", "name": "Women Helpline"},
            {"number": "100", "name": "Police"},
            {"number": "108", "name": "Ambulance"},
        ],
    })


def api_route_safety(request):
    """
    Compare candidate routes from free OSRM public routing and count verified alerts
    along each route geometry. Never guarantees any route is completely safe.
    """
    try:
        s_lat = float(request.GET.get("start_lat"))
        s_lng = float(request.GET.get("start_lng"))
        e_lat = float(request.GET.get("end_lat"))
        e_lng = float(request.GET.get("end_lng"))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "message": "Valid start/end coordinates are required."}, status=400)

    osrm_url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{s_lng},{s_lat};{e_lng},{e_lat}"
        f"?alternatives=true&overview=full&geometries=geojson"
    )
    try:
        req = urllib.request.Request(osrm_url, headers={"User-Agent": "NariSurakshaPortal/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return JsonResponse(
            {"success": False, "message": "Public routing service (OSRM) is temporarily unavailable. Please try again shortly."},
            status=503,
        )

    routes_raw = data.get("routes") or []
    verified_alerts = list(
        SafetyAlertReport.objects.filter(
            status="verified",
            latitude__isnull=False,
            longitude__isnull=False,
        )
    )

    compared = []
    for idx, route in enumerate(routes_raw[:3]):
        coords = route.get("geometry", {}).get("coordinates", [])
        # Sample route points for proximity check (within 1.0 km of any verified alert)
        step = max(1, len(coords) // 120)
        sampled = coords[::step]
        nearby_alert_ids = set()
        for alert in verified_alerts:
            for lng, lat in sampled:
                if _haversine_km(lat, lng, alert.latitude, alert.longitude) <= 1.0:
                    nearby_alert_ids.add(alert.id)
                    break

        compared.append({
            "index": idx + 1,
            "distance_km": round(route.get("distance", 0) / 1000.0, 2),
            "duration_min": round(route.get("duration", 0) / 60.0, 1),
            "nearby_verified_alerts": len(nearby_alert_ids),
            "geometry": route.get("geometry"),
        })

    return JsonResponse({
        "success": True,
        "routes": compared,
        "disclaimer": (
            "Route comparison uses ONLY verified community alerts currently stored in this portal "
            "and does NOT guarantee any route is completely safe. Lack of reports does not mean zero risk."
        ),
    })
