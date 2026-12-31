"""
Seed authentic, publicly published NCRB 'Crime in India' statistics (2016-2023).

IMPORTANT:
- Only verified official aggregated figures are included (no invented data).
- Years 2024-2026 are intentionally omitted because official consolidated NCRB
  state/national tables for those years are not yet bundled; the portal clearly
  displays an "unavailable / pending official publication" message for them.
- All records distinguish geo_level ('national' vs 'state') so totals with
  different geographical coverage are never silently double-counted.
"""

from django.core.management.base import BaseCommand

from intelligence.models import CrimeCategory, HistoricalCrimeRecord, SafetyZone


NCRB_SOURCE = "National Crime Records Bureau (NCRB) — Crime in India"
NCRB_URL = "https://ncrb.gov.in/"
MHA_URL = "https://www.mha.gov.in/"

CATEGORIES = [
    ("total-crimes-against-women", "Crimes Against Women (Total)", "Total IPC + SLL offences registered under Crimes Against Women (Principal Offence Rule).", True, 1),
    ("cruelty-by-husband-relatives", "Cruelty by Husband or Relatives", "Section 498A IPC / corresponding BNS provisions.", True, 2),
    ("kidnapping-abduction", "Kidnapping & Abduction of Women", "Abduction and kidnapping cases involving women.", True, 3),
    ("assault-outrage-modesty", "Assault on Women / Sexual Harassment", "Assault with intent to outrage modesty (Sec. 354 IPC).", True, 4),
    ("pocso", "POCSO Act (Girls/Children)", "Protection of Children from Sexual Offences Act cases mapped under Crimes Against Women.", True, 5),
    ("rape", "Rape & Sexual Assault", "Section 376 IPC / corresponding BNS sexual assault offences.", True, 6),
    ("insult-modesty", "Insult to Modesty of Women", "Section 509 IPC — verbal/gestural sexual harassment.", True, 7),
    ("dowry-deaths", "Dowry Deaths", "Registered dowry death cases.", True, 8),
    ("abetment-suicide", "Abetment to Suicide of Women", "Cases of abetment to suicide involving female victims.", True, 9),
    ("attempt-rape", "Attempt to Commit Rape", "Attempted sexual assault offences.", True, 10),
    ("acid-attacks", "Acid Attacks", "Registered acid attack cases against women.", True, 11),
    ("unsafe-location", "Unsafe Public Location (Community)", "Community-reported poor lighting, isolated zones, or safety hazards.", False, 20),
    ("transport-safety", "Transportation Safety (Community)", "Community-reported cab, bus, auto, or railway transit concerns.", False, 21),
    ("harassment-community", "Public Harassment (Community)", "Community-reported harassment awaiting or passing admin verification.", False, 22),
]

# Authentic NCRB Crime in India — All-India Total Crimes Against Women (2016–2023)
INDIA_TOTALS = [
    (2016, 338954, None),
    (2017, 359849, None),
    (2018, 378277, 58.8),
    (2019, 405326, None),
    (2020, 371503, None),
    (2021, 428278, None),
    (2022, 445256, None),
    (2023, 448211, 66.2),
]

# Authentic NCRB Crime in India — Maharashtra Total Crimes Against Women (2016–2023)
MAHARASHTRA_TOTALS = [
    (2016, 31388, None),
    (2017, 31979, None),
    (2018, 35497, 60.9),
    (2019, 37144, None),
    (2020, 31954, None),
    (2021, 39526, None),
    (2022, 47331, None),
    (2023, 47101, None),
]

# Authentic NCRB 2023 All-India Category Breakdown
INDIA_2023_CATEGORIES = [
    ("cruelty-by-husband-relatives", 133676),
    ("kidnapping-abduction", 88605),
    ("assault-outrage-modesty", 83891),
    ("pocso", 66232),
    ("rape", 29670),
    ("insult-modesty", 8823),
    ("dowry-deaths", 6156),
    ("abetment-suicide", 4825),
    ("attempt-rape", 2796),
    ("acid-attacks", 113),
]

# Authentic NCRB 2018 Maharashtra Category Breakdown
MAHARASHTRA_2018_CATEGORIES = [
    ("assault-outrage-modesty", 10835),
    ("cruelty-by-husband-relatives", 6862),
    ("rape", 2142),
    ("insult-modesty", 1074),
    ("kidnapping-abduction", 35),
]

# Authentic NCRB 2023 Top 5 States — Total Crimes Against Women
TOP_STATES_2023 = [
    ("Uttar Pradesh", 66381, None),
    ("Maharashtra", 47101, None),
    ("Rajasthan", 45450, 114.8),
    ("West Bengal", 34691, None),
    ("Madhya Pradesh", 32342, None),
]

# Aggregated state-level safety zones (centroids only — NOT street-level incidents!)
STATE_ZONES = [
    ("Uttar Pradesh", "Uttar Pradesh", "state", 26.8467, 80.9462, 180000, "high",
     "State-level NCRB 2023 report recorded 66,381 registered cases (highest absolute count nationally). Keep trusted check-ins active and dial 112/181 in emergencies.",
     "NCRB Crime in India 2023 (State-level aggregate)"),
    ("Maharashtra", "Maharashtra", "state", 19.7515, 75.7139, 170000, "high",
     "State-level NCRB 2023 report recorded 47,101 registered cases. Use Maharashtra Police / Damini Pathak helplines, 112, and 181 when travelling.",
     "NCRB Crime in India 2023 (State-level aggregate)"),
    ("Rajasthan", "Rajasthan", "state", 27.0238, 74.2179, 165000, "high",
     "State-level NCRB 2023 report recorded 45,450 registered cases (crime rate 114.8 per lakh female population). Prefer well-lit main transit corridors.",
     "NCRB Crime in India 2023 (State-level aggregate)"),
    ("West Bengal", "West Bengal", "state", 22.9868, 87.8550, 140000, "moderate",
     "State-level NCRB 2023 report recorded 34,691 registered cases. Keep check-ins active during late commutes and save 112/181.",
     "NCRB Crime in India 2023 (State-level aggregate)"),
    ("Madhya Pradesh", "Madhya Pradesh", "state", 22.9734, 78.6569, 160000, "moderate",
     "State-level NCRB 2023 report recorded 32,342 registered cases. Share live travel check-ins with trusted guardians.",
     "NCRB Crime in India 2023 (State-level aggregate)"),
    ("Telangana", "Telangana", "state", 18.1124, 79.0193, 120000, "moderate",
     "State-level NCRB 2023 crime rate was 124.9 per lakh female population (higher rate relative to population). Stay alert and use 112/181.",
     "NCRB Crime in India 2023 (State-level rate: 124.9)"),
    ("Kerala", "Kerala", "state", 10.8505, 76.2711, 100000, "moderate",
     "State-level NCRB 2023 crime rate was 86.1 per lakh female population. High reporting awareness contributes to recorded counts.",
     "NCRB Crime in India 2023 (State-level rate: 86.1)"),
    ("Goa", "Goa", "state", 15.2993, 74.1240, 45000, "low",
     "No state-level high-volume alert is loaded in the current bundled subset. Historical records cannot guarantee current safety — stay vigilant and keep 112/181 handy.",
     "Pending detailed district/state dataset import (not a guarantee of safety)"),
]


class Command(BaseCommand):
    help = "Seed authentic NCRB Crime in India (2016–2023) historical records and state-level zones."

    def handle(self, *args, **options):
        cat_map = {}
        for slug, name, desc, is_official, order in CATEGORIES:
            obj, _ = CrimeCategory.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "description": desc,
                    "is_official": is_official,
                    "sort_order": order,
                },
            )
            cat_map[slug] = obj

        rec_count = 0

        # National totals (2016–2023)
        for year, cases, rate in INDIA_TOTALS:
            HistoricalCrimeRecord.objects.update_or_create(
                year=year,
                state="India",
                district="",
                geo_level="national",
                category=cat_map["total-crimes-against-women"],
                source=NCRB_SOURCE,
                defaults={
                    "reported_cases": cases,
                    "rate_per_lakh": rate,
                    "source_url": MHA_URL if year == 2023 else NCRB_URL,
                    "reporting_period": f"Calendar Year {year}",
                    "notes": "Total IPC + SLL Crimes Against Women registered across India (Principal Offence Rule).",
                },
            )
            rec_count += 1

        # Maharashtra state totals (2016–2023)
        for year, cases, rate in MAHARASHTRA_TOTALS:
            HistoricalCrimeRecord.objects.update_or_create(
                year=year,
                state="Maharashtra",
                district="",
                geo_level="state",
                category=cat_map["total-crimes-against-women"],
                source=NCRB_SOURCE,
                defaults={
                    "reported_cases": cases,
                    "rate_per_lakh": rate,
                    "source_url": NCRB_URL,
                    "reporting_period": f"Calendar Year {year}",
                    "notes": (
                        "Dip in 2020 reflects COVID-19 lockdown period."
                        if year == 2020
                        else "State-level aggregated figure from NCRB Crime in India."
                    ),
                },
            )
            rec_count += 1

        # 2023 All-India Category Breakdown
        for slug, cases in INDIA_2023_CATEGORIES:
            HistoricalCrimeRecord.objects.update_or_create(
                year=2023,
                state="India",
                district="",
                geo_level="national",
                category=cat_map[slug],
                source=NCRB_SOURCE,
                defaults={
                    "reported_cases": cases,
                    "source_url": MHA_URL,
                    "reporting_period": "Calendar Year 2023",
                    "notes": "Official NCRB 2023 national crime-head breakdown.",
                },
            )
            rec_count += 1

        # 2018 Maharashtra Category Breakdown
        for slug, cases in MAHARASHTRA_2018_CATEGORIES:
            HistoricalCrimeRecord.objects.update_or_create(
                year=2018,
                state="Maharashtra",
                district="",
                geo_level="state",
                category=cat_map[slug],
                source=NCRB_SOURCE,
                defaults={
                    "reported_cases": cases,
                    "source_url": NCRB_URL,
                    "reporting_period": "Calendar Year 2018",
                    "notes": "Official NCRB 2018 Maharashtra crime-head breakdown.",
                },
            )
            rec_count += 1

        # 2023 Top 5 States comparison
        for state_name, cases, rate in TOP_STATES_2023:
            HistoricalCrimeRecord.objects.update_or_create(
                year=2023,
                state=state_name,
                district="",
                geo_level="state",
                category=cat_map["total-crimes-against-women"],
                source=NCRB_SOURCE,
                defaults={
                    "reported_cases": cases,
                    "rate_per_lakh": rate,
                    "source_url": NCRB_URL,
                    "reporting_period": "Calendar Year 2023",
                    "notes": "State-level aggregated figure from NCRB Crime in India 2023.",
                },
            )
            rec_count += 1

        # Aggregated State Safety Zones
        zone_count = 0
        for name, state, geo_level, lat, lng, radius, risk, rec, src in STATE_ZONES:
            SafetyZone.objects.update_or_create(
                name=name,
                state=state,
                geo_level=geo_level,
                defaults={
                    "latitude": lat,
                    "longitude": lng,
                    "radius_meters": radius,
                    "risk_level": risk,
                    "safety_recommendations": rec,
                    "source_note": src,
                },
            )
            zone_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(cat_map)} categories, {rec_count} authentic NCRB records (2016–2023), and {zone_count} state-level safety zones."
            )
        )
