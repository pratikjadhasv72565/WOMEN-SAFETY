from datetime import date, time
import json

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from intelligence.models import CrimeCategory, HistoricalCrimeRecord, SafetyAlertReport, VerificationAuditLog


class SafetyIntelligenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_ncrb_data", verbosity=0)
        cls.user = User.objects.create_user(
            username="intel_user",
            email="intel@example.com",
            password="StrongPassword!123",
        )
        cls.cat = CrimeCategory.objects.get(slug="unsafe-location")

    def test_seeded_ncrb_records_and_unavailable_years(self):
        self.assertTrue(HistoricalCrimeRecord.objects.filter(year=2023, state="India", reported_cases=448211).exists())
        self.assertTrue(HistoricalCrimeRecord.objects.filter(year=2023, state="Maharashtra", reported_cases=47101).exists())
        # Verify 2024–2026 are NOT fabricated
        self.assertFalse(HistoricalCrimeRecord.objects.filter(year__in=[2024, 2025, 2026]).exists())

        r = self.client.get("/api/intelligence/summary/?scope=national&year=2025")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(data["year_unavailable"])
        self.assertIn("2025", data["unavailable_message"])

    def test_pages_render_cleanly(self):
        for path in ["/safety-map/", "/safety-map/dashboard/"]:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, "Nari Suraksha")
            self.assertContains(r, "cannot guarantee current safety")

    def test_alert_submission_is_pending_and_private(self):
        c = Client()
        # Anonymous rejected
        unauth = c.post(
            "/api/intelligence/alerts/",
            data=json.dumps({
                "category": "unsafe-location",
                "general_location": "Station Road",
                "incident_date": date.today().isoformat(),
                "incident_time": "20:00",
                "description": "Street lights are not working near the bus stop.",
            }),
            content_type="application/json",
        )
        self.assertEqual(unauth.status_code, 401)

        # Authenticated succeeds as pending
        c.force_login(self.user)
        ok = c.post(
            "/api/intelligence/alerts/",
            data=json.dumps({
                "category": "unsafe-location",
                "general_location": "Station Road",
                "state": "Maharashtra",
                "district": "Pune",
                "incident_date": date.today().isoformat(),
                "incident_time": "20:00",
                "description": "Street lights are not working near the bus stop.",
                "latitude": 18.5289,
                "longitude": 73.8744,
            }),
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 201)
        alert_id = ok.json()["alert"]["id"]
        alert = SafetyAlertReport.objects.get(id=alert_id)
        self.assertEqual(alert.status, "pending")
        self.assertTrue(VerificationAuditLog.objects.filter(alert=alert, new_status="pending").exists())
        # Reporter PII must never appear in public JSON
        self.assertNotIn("intel_user", json.dumps(ok.json()["alert"]))
        self.assertNotIn("intel@example.com", json.dumps(ok.json()["alert"]))

        # Public default verified list must NOT include unverified alert
        pub = c.get("/api/intelligence/alerts/?status=verified").json()
        self.assertEqual(pub["verified_count"], 0)
        self.assertEqual(len(pub["alerts"]), 0)
