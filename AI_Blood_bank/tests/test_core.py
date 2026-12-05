import re
from datetime import date, timedelta

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.blood_request import BloodRequest
from app.models.donation import Donation
from app.models.donor import Donor
from app.models.inventory import Inventory
from app.models.notification import Notification
from app.models.user import User
from tests.base import PASSWORD, BaseTestCase


class AuthTests(BaseTestCase):
    def reg(self, **kw):
        data = {"full_name": "Asha Rao", "email": "asha@example.com", "phone": "9000000001", "password": PASSWORD,
                "confirm_password": PASSWORD, "role": "donor"}
        data.update(kw)
        return self.client.post("/register", data=data)

    def test_register_login_logout_donor(self):
        self.assertEqual(self.reg().status_code, 302)
        u = User.query.filter_by(email="asha@example.com").one()
        self.assertTrue(u.is_active)
        self.assertNotEqual(u.password_hash, PASSWORD)
        r = self.login(u)
        self.assertIn("/dashboard/donor", r.headers["Location"])
        self.assertEqual(self.client.get("/dashboard/donor").status_code, 200)
        self.logout()
        self.assertEqual(self.client.get("/dashboard/donor").status_code, 302)

    def test_weak_password_and_duplicate_rejected(self):
        self.reg(password="short1", confirm_password="short1")
        self.assertEqual(User.query.count(), 0)
        self.reg(password="allletters", confirm_password="allletters")
        self.assertEqual(User.query.count(), 0)
        self.reg()
        self.reg(phone="9000000002")  # same email
        self.reg(email="other@example.com")  # same phone
        self.assertEqual(User.query.count(), 1)

    def test_blood_bank_registration_needs_admin_approval(self):
        self.reg(role="blood_bank")
        u = User.query.one()
        self.assertFalse(u.is_active)
        self.assertEqual(self.login(u).status_code, 200)

    def test_cannot_self_register_as_admin(self):
        self.reg(role="admin")
        self.assertEqual(User.query.count(), 0)

    def test_lockout_after_failed_attempts(self):
        u = self.make_user("Donor")
        for _ in range(5):
            self.login(u, password="wrong-pass1")
        r = self.login(u)  # correct password but account is locked
        self.assertEqual(r.status_code, 429)
        u = db.session.get(User, u.id)
        self.assertTrue(u.is_locked)
        admin = self.make_user("Admin")
        self.login(admin)
        self.client.post(f"/admin/users/{u.id}/unlock")
        self.logout()
        self.assertEqual(self.login(u).status_code, 302)

    def test_unknown_user_gets_generic_message(self):
        r = self.client.post("/login", data={"email": "nobody@example.com", "password": "x"}, follow_redirects=True)
        self.assertIn("Invalid email or password", r.get_data(as_text=True))

    def test_open_redirect_is_blocked(self):
        u = self.make_user("Donor")
        r = self.client.post("/login?next=https://evil.example.org/", data={"email": u.email, "password": PASSWORD})
        self.assertNotIn("evil", r.headers["Location"])
        self.logout()
        r = self.client.post("/login?next=/notifications/", data={"email": u.email, "password": PASSWORD})
        self.assertTrue(r.headers["Location"].endswith("/notifications/"))

    def test_logout_requires_post(self):
        self.login(self.make_user("Donor"))
        self.assertEqual(self.client.get("/logout").status_code, 405)

    def test_change_password(self):
        u = self.make_user("Donor")
        self.login(u)
        self.client.post("/account", data={"current_password": "bad", "new_password": "Newpass123", "confirm_password": "Newpass123"})
        self.assertTrue(db.session.get(User, u.id).check_password(PASSWORD))
        self.client.post("/account", data={"current_password": PASSWORD, "new_password": "Newpass123", "confirm_password": "Newpass123"})
        self.assertTrue(db.session.get(User, u.id).check_password("Newpass123"))


class CsrfTests(BaseTestCase):
    csrf = True

    def token(self, path="/login"):
        html = self.client.get(path).get_data(as_text=True)
        return re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)

    def test_post_without_token_is_rejected(self):
        u = self.make_user("Donor")
        r = self.client.post("/login", data={"email": u.email, "password": PASSWORD})
        self.assertEqual(r.status_code, 400)

    def test_login_with_token_and_delete_buttons_carry_a_token(self):
        admin = self.make_user("Admin")
        h = self.make_hospital("Del Hospital", "REG-DEL")
        r = self.client.post("/login", data={"email": admin.email, "password": PASSWORD, "csrf_token": self.token()})
        self.assertEqual(r.status_code, 302)
        html = self.client.get("/hospital/").get_data(as_text=True)
        form = re.search(r'<form[^>]*action="/hospital/delete/\d+".*?</form>', html, re.S).group(0)
        self.assertIn('name="csrf_token"', form)  # regression: delete forms used to render a bare token string
        tok = re.search(r'name="csrf_token" value="([^"]+)"', form).group(1)
        self.assertEqual(self.client.post(f"/hospital/delete/{h.id}", data={"csrf_token": tok}).status_code, 302)
        self.assertIsNone(db.session.get(type(h), h.id))


class SecurityTests(BaseTestCase):
    def test_xss_in_user_content_is_escaped(self):
        self.make_user("Admin", email="admin@example.com")
        h = self.make_hospital()
        u = self.make_user("Hospital", hospital=h, name="<script>alert(1)</script>")
        self.add_stock()
        self.login(u)
        self.client.post("/hospital/requests/new", data=self.request_payload(patient_name="<img src=x onerror=alert(1)>"))
        html = self.client.get("/hospital/requests").get_data(as_text=True)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_donor_name_cannot_break_out_of_confirm_dialog(self):
        admin = self.make_user("Admin")
        self.add_stock()
        donor = self.make_donor(self.make_user("Donor", name="x');alert(1);//"))
        req = BloodRequest(patient_name="P Q", blood_group="O+", units=1, hospital_name="H", created_by_id=admin.id, status="Waiting for Donor")
        db.session.add(req)
        db.session.commit()
        self.login(admin)
        html = self.client.get(f"/ai/recommend/{req.id}").get_data(as_text=True)
        self.assertNotIn("return confirm", html)               # no inline handler built from user data
        self.assertNotIn("x');alert(1);//", html)               # the raw payload is never emitted unescaped

    def test_security_headers_present(self):
        r = self.client.get("/login")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")

    def test_authenticated_pages_are_not_cacheable(self):
        self.login(self.make_user("Donor"))
        self.assertEqual(self.client.get("/dashboard/donor").headers["Cache-Control"], "no-store")


class RoleAccessTests(BaseTestCase):
    def test_access_matrix(self):
        users = {r: self.make_user(r) for r in ("Admin", "Blood Bank", "Donor", "Patient")}
        expected = {
            "/admin/dashboard": {"Admin"}, "/admin/users": {"Admin"}, "/admin/audit": {"Admin"},
            "/reports/": {"Admin", "Blood Bank"}, "/donations/": {"Admin", "Blood Bank"},
            "/inventory/": {"Admin", "Blood Bank"}, "/blood-issue/": {"Admin", "Blood Bank"},
            "/hospital/": {"Admin", "Blood Bank"}, "/donors/": {"Admin", "Blood Bank", "Donor"},
            "/blood-requests/": {"Admin", "Blood Bank", "Patient"},
        }
        for url, allowed in expected.items():
            for role, user in users.items():
                self.login(user)
                code = self.client.get(url).status_code
                self.logout()
                self.assertEqual(code == 200, role in allowed, f"{role} -> {url} gave {code}")

    def test_anonymous_redirected_to_login(self):
        for url in ("/admin/dashboard", "/donors/", "/hospital/dashboard", "/notifications/", "/reports/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/login", r.headers["Location"])

    def test_each_role_dashboard_renders(self):
        for role, url in (("Admin", "/admin/dashboard"), ("Blood Bank", "/dashboard/blood-bank"),
                          ("Donor", "/dashboard/donor"), ("Patient", "/dashboard/patient")):
            self.login(self.make_user(role))
            self.assertEqual(self.client.get(url).status_code, 200, url)
            self.assertEqual(self.client.get("/dashboard").status_code, 302)
            self.logout()


class StaffWorkflowTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.make_user("Admin")
        self.bank = self.make_user("Blood Bank")

    def test_fifo_deduction_prefers_earliest_expiry_and_skips_expired(self):
        self.add_stock("A+", 2, days=-3)      # expired
        late = self.add_stock("A+", 5, days=30)
        early = self.add_stock("A+", 3, days=5)
        from app.services.inventory_service import InventoryService
        self.assertEqual(InventoryService.get_available_units("A+"), 8)
        self.assertFalse(InventoryService.deduct_stock("A+", 9))
        self.assertTrue(InventoryService.deduct_stock("A+", 4))
        self.assertEqual((db.session.get(Inventory, early.id).units, db.session.get(Inventory, late.id).units), (0, 4))

    def test_record_donation_updates_stock_donor_and_notifies(self):
        donor = self.make_donor(group="B+", last_donation=date.today() - timedelta(days=200))
        self.login(self.bank)
        r = self.client.post("/donations/add", data={"donor_id": donor.id, "donation_date": date.today().isoformat(),
                                                    "units": 1, "component": "Whole Blood"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Donation.query.count(), 1)
        self.assertEqual(Inventory.query.filter_by(blood_group="B+").one().units, 1)
        self.assertEqual(db.session.get(Donor, donor.id).last_donation, date.today())
        self.assertEqual(Notification.query.filter_by(user_id=donor.user_id).count(), 1)

    def test_donation_blocked_inside_minimum_interval(self):
        donor = self.make_donor(last_donation=date.today() - timedelta(days=10))
        self.login(self.bank)
        self.client.post("/donations/add", data={"donor_id": donor.id, "donation_date": date.today().isoformat(), "units": 1, "component": "Whole Blood"})
        self.assertEqual(Donation.query.count(), 0)

    def test_future_donation_date_rejected(self):
        donor = self.make_donor()
        self.login(self.bank)
        self.client.post("/donations/add", data={"donor_id": donor.id, "donation_date": (date.today() + timedelta(days=2)).isoformat(), "units": 1, "component": "Whole Blood"})
        self.assertEqual(Donation.query.count(), 0)

    def test_inventory_add_edit_delete_and_validation(self):
        self.login(self.bank)
        past = (date.today() - timedelta(days=1)).isoformat()
        self.client.post("/inventory/add", data={"blood_group": "O-", "component": "Whole Blood", "units": 3, "expiry_date": past})
        self.assertEqual(Inventory.query.count(), 0)
        future = (date.today() + timedelta(days=10)).isoformat()
        self.client.post("/inventory/add", data={"blood_group": "O-", "component": "Whole Blood", "units": 3, "expiry_date": future})
        item = Inventory.query.one()
        self.client.post(f"/inventory/edit/{item.id}", data={"units": 0, "expiry_date": future})
        self.assertEqual(db.session.get(Inventory, item.id).units, 0)
        self.client.post(f"/inventory/edit/{item.id}", data={"units": -4, "expiry_date": future})
        self.assertEqual(db.session.get(Inventory, item.id).units, 0)
        self.client.post(f"/inventory/delete/{item.id}")
        self.assertEqual(Inventory.query.count(), 0)
        self.assertTrue(AuditLog.query.filter_by(action="stock_corrected").count() >= 1)

    def test_manual_issue_deducts_stock_and_uses_logged_in_issuer(self):
        self.add_stock("O+", 5)
        self.login(self.bank)
        self.client.post("/blood-issue/add", data={"patient_name": "Walk In", "hospital_name": "Clinic X", "blood_group": "O+",
                                                  "component": "Whole Blood", "units": 2, "issued_by": "Spoofed Name"})
        from app.models.blood_issue import BloodIssue
        issue = BloodIssue.query.one()
        self.assertEqual(issue.issued_by, self.bank.full_name)
        self.assertEqual(Inventory.query.one().units, 3)
        self.client.post("/blood-issue/add", data={"patient_name": "Too Many", "hospital_name": "Clinic X", "blood_group": "O+",
                                                  "component": "Whole Blood", "units": 9})
        self.assertEqual(BloodIssue.query.count(), 1)

    def test_patient_sees_only_own_requests_and_staff_decides(self):
        self.add_stock("O+", 5)
        p1, p2 = self.make_user("Patient"), self.make_user("Patient")
        for p, name in ((p1, "Own Patient"), (p2, "Foreign Patient")):
            self.login(p)
            self.client.post("/blood-requests/add", data=self.request_payload(patient_name=name))
            self.logout()
        self.login(p1)
        html = self.client.get("/blood-requests/").get_data(as_text=True)
        self.assertIn("Own Patient", html)
        self.assertNotIn("Foreign Patient", html)
        foreign = BloodRequest.query.filter_by(patient_name="Foreign Patient").one()
        self.assertEqual(self.client.get(f"/blood-requests/view/{foreign.id}").status_code, 404)
        self.assertEqual(self.client.post(f"/blood-requests/approve/{foreign.id}").status_code, 403)

    def test_reports_page_and_csv_exports(self):
        self.add_stock("O+", 5)
        self.login(self.admin)
        self.assertEqual(self.client.get("/reports/?from=2020-01-01&to=2030-01-01").status_code, 200)
        for kind in ("requests", "issues", "inventory", "donations", "donors"):
            r = self.client.get(f"/reports/export/{kind}.csv")
            self.assertEqual((r.status_code, r.mimetype), (200, "text/csv"), kind)
        self.assertEqual(self.client.get("/reports/export/users.csv").status_code, 404)

    def test_admin_user_management(self):
        u = self.make_user("Blood Bank", active=False)
        self.login(self.admin)
        self.assertEqual(self.client.get("/admin/users?state=inactive&q=Blood").status_code, 200)
        self.client.post(f"/admin/users/{u.id}/toggle")
        self.assertTrue(db.session.get(User, u.id).is_active)
        self.client.post(f"/admin/users/{self.admin.id}/toggle")   # cannot deactivate yourself
        self.assertTrue(db.session.get(User, self.admin.id).is_active)
        self.assertEqual(self.client.get("/admin/audit").status_code, 200)

    def test_email_is_honest_when_not_configured(self):
        self.add_stock("O+", 5)
        donor = self.make_donor()
        req = BloodRequest(patient_name="P Q", blood_group="O+", units=1, hospital_name="H", created_by_id=self.admin.id, status="Waiting for Donor")
        db.session.add(req)
        db.session.commit()
        self.login(self.admin)
        r = self.client.post(f"/ai/send-email/{donor.id}/{req.id}", follow_redirects=True)
        self.assertIn("Email NOT sent", r.get_data(as_text=True))
        self.assertEqual(AuditLog.query.filter_by(action="donor_contacted").count(), 0)

    def test_pagination(self):
        for i in range(20):
            self.make_hospital(f"Hosp {i:02d}", f"R-{i:03d}")
        self.login(self.admin)
        page2 = self.client.get("/hospital/?page=2").get_data(as_text=True)
        self.assertIn("Showing page 2 of 2", page2)
        self.assertEqual(self.client.get("/hospital/?page=99").status_code, 200)
        self.assertEqual(self.client.get("/hospital/?page=abc").status_code, 200)

    def test_health_and_404(self):
        self.assertEqual(self.client.get("/health").get_json()["status"], "ok")
        self.assertEqual(self.client.get("/nope").status_code, 404)


class RecommenderTests(BaseTestCase):
    def test_compatibility_and_cooldown(self):
        from app.ai.services import AIService
        admin = self.make_user("Admin")
        ok = self.make_donor(group="O-", last_donation=date.today() - timedelta(days=200))
        recent = self.make_donor(group="O-", last_donation=date.today() - timedelta(days=10))
        wrong = self.make_donor(group="AB+")
        req = BloodRequest(patient_name="P Q", blood_group="A+", units=1, hospital_name="H", created_by_id=admin.id)
        db.session.add(req)
        db.session.commit()
        ids = [r["donor"].id if isinstance(r, dict) else r.donor.id for r in AIService.get_recommendations(req)]
        self.assertIn(ok.id, ids)
        self.assertNotIn(recent.id, ids)
        self.assertNotIn(wrong.id, ids)
