from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contacts.models import SOSAlert, TrustedContact
from reports.models import SafetyReport
from safety.models import AuthToken, SafetyCheckIn, UserProfile


VALID_PASSWORD = "StrongPassword!123"


class SheSafeApiAndWebTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="alice_safe",
            email="alice@example.com",
            password=VALID_PASSWORD,
        )
        UserProfile.objects.create(user=self.user, phone_number="9876543210")

        self.other_user = User.objects.create_user(
            username="bob_other",
            email="bob@example.com",
            password=VALID_PASSWORD,
        )
        UserProfile.objects.create(user=self.other_user, phone_number="9123456789")

        self.token, _ = AuthToken.issue(self.user, device_name="test-device")
        self.other_token, _ = AuthToken.issue(self.other_user, device_name="bob-device")

    def _auth(self, token=None):
        return {"HTTP_AUTHORIZATION": f"Bearer {token or self.token}"}

    # ---------------- Health & Config ----------------

    def test_health_and_config_public(self):
        r_health = self.client.get("/api/health/")
        self.assertEqual(r_health.status_code, 200)
        self.assertTrue(r_health.json()["success"])

        r_cfg = self.client.get("/api/config/")
        self.assertEqual(r_cfg.status_code, 200)
        cfg = r_cfg.json()
        self.assertEqual(
            [x["value"] for x in cfg["relationship_choices"]],
            [c[0] for c in TrustedContact.RELATIONSHIP_CHOICES],
        )
        self.assertEqual(
            [x["value"] for x in cfg["report_types"]],
            [c[0] for c in SafetyReport.REPORT_TYPES],
        )

    # ---------------- Authentication ----------------

    def test_register_login_me_logout_token_lifecycle(self):
        # Register with weak password should fail
        bad = self.client.post(
            "/api/auth/register/",
            data={
                "username": "new_user",
                "email": "new@example.com",
                "phone": "9988776655",
                "password": "weakpassword",
                "confirm_password": "weakpassword",
            },
            content_type="application/json",
        )
        self.assertEqual(bad.status_code, 400)

        # Register valid user
        ok = self.client.post(
            "/api/auth/register/",
            data={
                "username": "priya_test",
                "email": "priya@example.com",
                "phone": "+919988776655",
                "password": VALID_PASSWORD,
                "confirm_password": VALID_PASSWORD,
            },
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 201)
        data = ok.json()
        self.assertTrue(data["success"])
        tok = data["token"]
        # Raw token must NOT be stored verbatim in DB
        self.assertFalse(AuthToken.objects.filter(key_hash=tok).exists())
        self.assertTrue(AuthToken.objects.filter(key_hash=AuthToken.hash_token(tok)).exists())

        # /me works with valid token
        me = self.client.get("/api/auth/me/", **self._auth(tok))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["username"], "priya_test")

        # Login with email works
        login_res = self.client.post(
            "/api/auth/login/",
            data={"username": "priya@example.com", "password": VALID_PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(login_res.status_code, 200)
        tok2 = login_res.json()["token"]

        # Logout revokes tok2
        out = self.client.post("/api/auth/logout/", **self._auth(tok2))
        self.assertEqual(out.status_code, 200)
        self.assertTrue(out.json()["token_revoked"])

        # Revoked token is rejected
        after = self.client.get("/api/auth/me/", **self._auth(tok2))
        self.assertEqual(after.status_code, 401)

    def test_api_register_without_token_then_login(self):
        reg = self.client.post(
            "/api/auth/register/",
            data={
                "username": "anita_mob",
                "email": "anita@example.com",
                "phone": "9876501234",
                "password": VALID_PASSWORD,
                "confirm_password": VALID_PASSWORD,
                "issue_token": False,
            },
            content_type="application/json",
        )
        self.assertEqual(reg.status_code, 201)
        data = reg.json()
        self.assertTrue(data["success"])
        self.assertNotIn("token", data)
        created_user = User.objects.get(username="anita_mob")
        self.assertEqual(AuthToken.objects.filter(user=created_user).count(), 0)

        # User can then sign in on Login screen
        login_res = self.client.post(
            "/api/auth/login/",
            data={"username": "anita_mob", "password": VALID_PASSWORD},
            content_type="application/json",
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertIn("token", login_res.json())

    def test_web_register_redirects_to_login_without_autologin(self):
        res = self.client.post(
            "/register/",
            data={
                "username": "meera_web",
                "email": "meera@example.com",
                "phone": "9876504321",
                "password": VALID_PASSWORD,
                "confirm_password": VALID_PASSWORD,
            },
        )
        self.assertRedirects(res, reverse("login"), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(username="meera_web").exists())
        self.assertNotIn("_auth_user_id", self.client.session)

        login_page = self.client.get(reverse("login"))
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, "Account created for meera_web! Please sign in to continue.")
        self.assertContains(login_page, 'class="login-success"')

    def test_private_endpoints_require_auth(self):
        for url in ["/api/auth/me/", "/api/dashboard/", "/api/contacts/", "/api/sos/", "/api/checkins/", "/api/reports/"]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 401, f"Expected 401 for {url}")

        res_sos = self.client.post("/contacts/sos/", data={})
        self.assertEqual(res_sos.status_code, 401)
        self.assertEqual(SOSAlert.objects.count(), 0)

    def test_login_open_redirect_blocked(self):
        res = self.client.post(
            "/login/",
            data={"email": "alice_safe", "password": VALID_PASSWORD, "next": "https://evil.example/phish"},
        )
        self.assertRedirects(res, "/", fetch_redirect_response=False)

    # ---------------- Trusted Contacts ----------------

    def test_contacts_crud_validation_and_isolation(self):
        # Invalid phone rejected
        bad_phone = self.client.post(
            "/api/contacts/",
            data={"name": "Mom", "phone": "abc123", "relationship": "parent"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(bad_phone.status_code, 400)

        # Invalid relationship rejected
        bad_rel = self.client.post(
            "/api/contacts/",
            data={"name": "Mom", "phone": "9876543210", "relationship": "neighbor"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(bad_rel.status_code, 400)

        # Add first contact -> auto primary
        c1 = self.client.post(
            "/api/contacts/",
            data={"name": "Mom", "phone": "98765-43210", "relationship": "parent"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(c1.status_code, 201)
        c1_id = c1.json()["contact"]["id"]
        self.assertTrue(c1.json()["contact"]["is_primary"])
        self.assertEqual(c1.json()["contact"]["phone"], "9876543210")

        # Add second contact and promote
        c2 = self.client.post(
            "/api/contacts/",
            data={"name": "Sister", "phone": "+91 90000 11111", "relationship": "sibling"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(c2.status_code, 201)
        c2_id = c2.json()["contact"]["id"]
        self.assertFalse(c2.json()["contact"]["is_primary"])

        # Promote c2
        p = self.client.post(f"/api/contacts/{c2_id}/set-primary/", **self._auth())
        self.assertEqual(p.status_code, 200)
        self.assertTrue(TrustedContact.objects.get(id=c2_id).is_primary)
        self.assertFalse(TrustedContact.objects.get(id=c1_id).is_primary)

        # Other user cannot read, edit, or delete Alice's contact
        self.assertEqual(self.client.get(f"/api/contacts/{c2_id}/", **self._auth(self.other_token)).status_code, 404)
        self.assertEqual(
            self.client.patch(
                f"/api/contacts/{c2_id}/",
                data={"name": "Hacked"},
                content_type="application/json",
                **self._auth(self.other_token),
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(f"/api/contacts/{c2_id}/", **self._auth(self.other_token)).status_code, 404)

        # Delete primary promotes remaining contact
        del_res = self.client.delete(f"/api/contacts/{c2_id}/", **self._auth())
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(TrustedContact.objects.get(id=c1_id).is_primary)

    def test_web_delete_contact_rejects_get(self):
        c = TrustedContact.objects.create(user=self.user, name="Dad", phone="9999988888", relationship="parent")
        self.client.force_login(self.user)
        res = self.client.get(reverse("delete_contact", args=[c.id]))
        self.assertEqual(res.status_code, 405)
        self.assertTrue(TrustedContact.objects.filter(id=c.id).exists())

    # ---------------- Emergency SOS ----------------

    def test_sos_validation_dedup_and_honest_status(self):
        contact = TrustedContact.objects.create(
            user=self.user, name="Mom", phone="9876543210", relationship="parent", is_primary=True
        )

        # Invalid latitude rejected
        bad = self.client.post(
            "/api/sos/",
            data={"latitude": 200, "longitude": 77.2},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(bad.status_code, 400)

        # Cannot trigger SOS targeting another user's contact
        other_c = TrustedContact.objects.create(
            user=self.other_user, name="Bob Mom", phone="9111122222", relationship="parent"
        )
        cross = self.client.post(
            "/api/sos/",
            data={"contact_id": other_c.id},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(cross.status_code, 404)

        # First SOS without GPS
        r1 = self.client.post(
            "/api/sos/",
            data={"contact_id": contact.id, "client_request_id": "req-abc"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertFalse(d1["location_available"])
        self.assertEqual(d1["sms_delivery_status"], "composer_only")
        alert_id = d1["alert_id"]

        # Duplicate request with same client_request_id does NOT create second row
        r2 = self.client.post(
            "/api/sos/",
            data={"contact_id": contact.id, "client_request_id": "req-abc"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()["deduplicated"])
        self.assertEqual(r2.json()["alert_id"], alert_id)
        self.assertEqual(SOSAlert.objects.filter(user=self.user).count(), 1)

        # Rapid follow-up with GPS enriches existing alert rather than duplicating
        r3 = self.client.post(
            "/api/sos/",
            data={"contact_id": contact.id, "latitude": 28.6139, "longitude": 77.2090, "accuracy": 15},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(r3.status_code, 200)
        self.assertTrue(r3.json()["deduplicated"])
        self.assertTrue(r3.json()["location_available"])
        self.assertEqual(SOSAlert.objects.filter(user=self.user).count(), 1)

        # Resolve
        res_ok = self.client.post(f"/api/sos/{alert_id}/resolve/", **self._auth())
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.json()["alert"]["status"], "resolved")

    # ---------------- Safety Check-In ----------------

    def test_checkin_lifecycle_and_expiry(self):
        # Invalid duration rejected
        bad = self.client.post(
            "/api/checkins/",
            data={"duration_minutes": 1, "trusted_contact": "Mom"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(bad.status_code, 400)

        # Valid check-in
        ok = self.client.post(
            "/api/checkins/",
            data={"duration_minutes": 30, "trusted_contact": "Mom", "message": "Heading home"},
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(ok.status_code, 201)
        ci_id = ok.json()["checkin"]["id"]
        self.assertFalse(ok.json()["checkin"]["auto_alert_enabled"])
        self.assertIsNotNone(ok.json()["checkin"]["expires_at"])

        # Force expiry in DB and confirm GET transitions to expired
        SafetyCheckIn.objects.filter(id=ci_id).update(expires_at=timezone.now() - timedelta(minutes=1))
        lst = self.client.get("/api/checkins/", **self._auth())
        self.assertEqual(lst.status_code, 200)
        self.assertIsNone(lst.json()["active_checkin"])
        self.assertEqual(SafetyCheckIn.objects.get(id=ci_id).status, "expired")

        # Complete & cancel on a fresh check-in
        ci2 = self.client.post(
            "/api/checkins/",
            data={"duration_minutes": 15, "trusted_contact": "Sister"},
            content_type="application/json",
            **self._auth(),
        ).json()["checkin"]["id"]
        done = self.client.post(f"/api/checkins/{ci2}/complete/", **self._auth())
        self.assertEqual(done.json()["checkin"]["status"], "completed")

        # Cross-user check-in access blocked
        self.assertEqual(self.client.get(f"/api/checkins/{ci2}/", **self._auth(self.other_token)).status_code, 404)

    # ---------------- Incident Reports & Evidence Security ----------------

    def test_reports_validation_file_upload_and_isolation(self):
        # Reject unsupported extension
        bad_file = SimpleUploadedFile("malware.exe", b"MZ...", content_type="application/octet-stream")
        res_bad = self.client.post(
            "/api/reports/",
            data={
                "report_type": "harassment",
                "incident_date": "2026-12-20",
                "incident_time": "19:30",
                "location": "MG Road",
                "description": "Suspicious individual followed near metro exit.",
                "evidence": bad_file,
            },
            **self._auth(),
        )
        self.assertEqual(res_bad.status_code, 400)

        # Reject future date
        res_future = self.client.post(
            "/api/reports/",
            data={
                "report_type": "unsafe_location",
                "incident_date": "2099-01-01",
                "incident_time": "12:00",
                "location": "Test",
                "description": "Testing future date rejection.",
            },
            content_type="application/json",
            **self._auth(),
        )
        self.assertEqual(res_future.status_code, 400)

        # Valid report with TXT evidence
        good_file = SimpleUploadedFile("notes.txt", b"Observed poor street lighting.", content_type="text/plain")
        res_ok = self.client.post(
            "/api/reports/",
            data={
                "report_type": "unsafe_location",
                "incident_date": "2026-12-20",
                "incident_time": "21:15",
                "location": "Sector 14 Lane",
                "description": "Street lights were out for three consecutive blocks.",
                "evidence": good_file,
            },
            **self._auth(),
        )
        self.assertEqual(res_ok.status_code, 201)
        report_id = res_ok.json()["report"]["id"]

        # Owner can download evidence
        ev_owner = self.client.get(f"/api/reports/{report_id}/evidence/", **self._auth())
        self.assertEqual(ev_owner.status_code, 200)
        self.assertEqual(ev_owner.headers.get("X-Content-Type-Options"), "nosniff")
        b"".join(ev_owner.streaming_content)
        ev_owner.close()

        # Other user CANNOT view report or download evidence
        self.assertEqual(self.client.get(f"/api/reports/{report_id}/", **self._auth(self.other_token)).status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/reports/{report_id}/evidence/", **self._auth(self.other_token)).status_code,
            404,
        )

        # Cleanup uploaded test file
        del_res = self.client.delete(f"/api/reports/{report_id}/", **self._auth())
        self.assertEqual(del_res.status_code, 200)

    # ---------------- Web Pages Render Cleanly ----------------

    def test_web_pages_render_and_css_fixed(self):
        # Public pages
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/login/").status_code, 200)
        self.assertEqual(self.client.get("/register/").status_code, 200)
        res_page = self.client.get("/resources/")
        self.assertEqual(res_page.status_code, 200)
        self.assertContains(res_page, 'id="sosModal"')

        # Authenticated pages
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/trusted-contacts/").status_code, 200)
        self.assertEqual(self.client.get("/checkin/").status_code, 200)
        rep = self.client.get("/safety-report/")
        self.assertEqual(rep.status_code, 200)
        self.assertContains(rep, "/static/safety_report.css")
        self.assertNotContains(rep, 'href="/static.css"')

        # Logout rejects GET
        self.assertEqual(self.client.get("/logout/").status_code, 405)
