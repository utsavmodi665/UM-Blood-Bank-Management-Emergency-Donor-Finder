"""Hospital portal: isolation, verification and the request lifecycle."""
from app.extensions import db
from app.hospital.models import HOSPITAL_PENDING, HOSPITAL_SUSPENDED, Hospital
from app.models.audit_log import AuditLog
from app.models.blood_issue import BloodIssue
from app.models.blood_request import BloodRequest
from app.models.notification import Notification
from app.models.user import User
from tests.base import PASSWORD, BaseTestCase


class HospitalPortalTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.h1 = self.make_hospital("City Hospital", "REG-001")
        self.h2 = self.make_hospital("Rival Hospital", "REG-002")
        self.u1 = self.make_user("Hospital", hospital=self.h1, email="a@city.example.com")
        self.u1b = self.make_user("Hospital", hospital=self.h1, email="b@city.example.com")   # colleague, same hospital
        self.u2 = self.make_user("Hospital", hospital=self.h2, email="a@rival.example.com")
        self.admin = self.make_user("Admin", email="admin@x.example.com")
        self.bank = self.make_user("Blood Bank", email="bank@x.example.com")
        self.add_stock("O+", 10)

    def raise_request(self, user, **kw):
        self.login(user)
        r = self.client.post("/hospital/requests/new", data=self.request_payload(**kw))
        self.logout()
        return r

    # ---- login / routing -----------------------------------------------
    def test_hospital_login_lands_on_portal(self):
        r = self.login(self.u1)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/hospital/dashboard", r.headers["Location"])

    def test_dashboard_renders_with_hospital_name_and_theme(self):
        self.login(self.u1)
        html = self.client.get("/hospital/dashboard").get_data(as_text=True)
        self.assertIn("City Hospital", html)
        self.assertIn("portal-hospital", html)
        self.assertIn("New blood request", html)
        self.assertNotIn("Audit Log", html)
        self.assertNotIn("/donors/", html)

    # ---- isolation: what a hospital must NOT reach ------------------------
    def test_hospital_cannot_open_staff_or_admin_pages(self):
        self.login(self.u1)
        for url in ["/admin/dashboard", "/admin/users", "/admin/audit", "/donors/", "/inventory/", "/inventory/add",
                    "/blood-issue/", "/blood-requests/", "/reports/", "/donations/", "/ai/recommend/1",
                    "/hospital/", "/hospital/add", "/hospital/view/1", "/hospital/edit/1", "/dashboard/blood-bank"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_hospital_cannot_use_staff_actions(self):
        self.raise_request(self.u1)
        req = BloodRequest.query.first()
        self.login(self.u1)
        self.assertEqual(self.client.post(f"/blood-requests/approve/{req.id}").status_code, 403)
        self.assertEqual(self.client.post(f"/blood-requests/reject/{req.id}", data={"note": "x"}).status_code, 403)
        self.assertEqual(self.client.post(f"/blood-requests/delete/{req.id}").status_code, 403)
        self.assertEqual(self.client.post(f"/hospital/{self.h1.id}/status", data={"status": "Suspended"}).status_code, 403)
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Pending")

    def test_hospital_requests_are_private_to_that_hospital(self):
        self.raise_request(self.u1, patient_name="Alpha Patient")
        self.raise_request(self.u2, patient_name="Beta Patient")
        a = BloodRequest.query.filter_by(patient_name="Alpha Patient").one()
        b = BloodRequest.query.filter_by(patient_name="Beta Patient").one()
        self.login(self.u1)
        html = self.client.get("/hospital/requests").get_data(as_text=True)
        self.assertIn("Alpha Patient", html)
        self.assertNotIn("Beta Patient", html)
        # direct object access to another hospital's request is a 404 (no information leak)
        self.assertEqual(self.client.get(f"/hospital/requests/{b.id}").status_code, 404)
        self.assertEqual(self.client.get(f"/hospital/requests/{b.id}/edit").status_code, 404)
        self.assertEqual(self.client.post(f"/hospital/requests/{b.id}/cancel").status_code, 404)
        self.assertEqual(db.session.get(BloodRequest, b.id).status, "Pending")
        self.assertEqual(self.client.get(f"/hospital/requests/{a.id}").status_code, 200)

    def test_colleagues_in_same_hospital_share_requests(self):
        self.raise_request(self.u1, patient_name="Shared Patient")
        req = BloodRequest.query.one()
        self.login(self.u1b)
        self.assertEqual(self.client.get(f"/hospital/requests/{req.id}").status_code, 200)
        self.assertIn("Shared Patient", self.client.get("/hospital/requests").get_data(as_text=True))

    def test_issue_slips_are_scoped_to_own_hospital(self):
        self.raise_request(self.u1)
        req = BloodRequest.query.one()
        self.login(self.bank)
        self.client.post(f"/blood-requests/approve/{req.id}")
        self.logout()
        issue = BloodIssue.query.one()
        self.login(self.u1)
        self.assertEqual(self.client.get(f"/hospital/issues/{issue.id}/slip").status_code, 200)
        self.assertIn(issue.patient_name, self.client.get("/hospital/issues").get_data(as_text=True))
        self.logout()
        self.login(self.u2)
        self.assertEqual(self.client.get(f"/hospital/issues/{issue.id}/slip").status_code, 404)
        self.assertNotIn(issue.patient_name, self.client.get("/hospital/issues").get_data(as_text=True))

    def test_availability_page_hides_exact_counts(self):
        self.login(self.u1)
        html = self.client.get("/hospital/availability").get_data(as_text=True)
        self.assertIn("Available", html)
        self.assertNotIn(">10<", html)

    # ---- creating requests -----------------------------------------------------
    def test_request_is_bound_to_hospital_not_form_input(self):
        self.raise_request(self.u1, hospital_name="Totally Fake Name")
        req = BloodRequest.query.one()
        self.assertEqual(req.hospital_id, self.h1.id)
        self.assertEqual(req.hospital_name, "City Hospital")
        self.assertEqual(req.created_by_id, self.u1.id)
        self.assertEqual(req.status, "Pending")
        self.assertEqual(req.reference, f"REQ-{req.id:06d}")

    def test_staff_are_notified_and_emergency_is_flagged(self):
        self.raise_request(self.u1, priority="Emergency")
        for staff in (self.admin, self.bank):
            notes = Notification.query.filter_by(user_id=staff.id).all()
            self.assertEqual(len(notes), 1)
            self.assertIn("EMERGENCY", notes[0].title)
        self.assertEqual(Notification.query.filter_by(user_id=self.u1.id).count(), 0)

    def test_duplicate_open_request_is_blocked(self):
        self.raise_request(self.u1)
        self.raise_request(self.u1b)  # colleague double-submits the same patient
        self.assertEqual(BloodRequest.query.count(), 1)

    def test_same_patient_different_group_is_allowed(self):
        self.raise_request(self.u1)
        self.raise_request(self.u1, blood_group="A+")
        self.assertEqual(BloodRequest.query.count(), 2)

    def test_open_request_limit(self):
        self.app.config["MAX_OPEN_REQUESTS_PER_HOSPITAL"] = 2
        for i in range(3):
            self.raise_request(self.u1, patient_name=f"Patient Number {i}")
        self.assertEqual(BloodRequest.query.count(), 2)

    def test_validation_errors_are_shown_and_nothing_saved(self):
        self.login(self.u1)
        r = self.client.post("/hospital/requests/new", data=self.request_payload(units=0, patient_name="ab"))
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("This field is required.", html)
        self.assertIn("between 3 and 120 characters", html)
        self.assertEqual(BloodRequest.query.count(), 0)

    def test_past_required_date_rejected(self):
        self.login(self.u1)
        self.client.post("/hospital/requests/new", data=self.request_payload(required_date="2000-01-01"))
        self.assertEqual(BloodRequest.query.count(), 0)

    # ---- verification gate ------------------------------------------------------
    def test_pending_hospital_cannot_raise_requests(self):
        h = self.make_hospital("New Hosp", "REG-009", status=HOSPITAL_PENDING)
        u = self.make_user("Hospital", hospital=h)
        self.login(u)
        r = self.client.post("/hospital/requests/new", data=self.request_payload())
        self.assertEqual(r.status_code, 302)
        self.assertEqual(BloodRequest.query.count(), 0)
        self.assertIn("awaiting verification", self.client.get("/hospital/dashboard").get_data(as_text=True).lower())

    def test_suspended_hospital_cannot_raise_requests(self):
        self.h1.status = HOSPITAL_SUSPENDED
        db.session.commit()
        self.login(self.u1)
        self.client.post("/hospital/requests/new", data=self.request_payload())
        self.assertEqual(BloodRequest.query.count(), 0)

    def test_staff_can_verify_and_suspend_hospital(self):
        h = self.make_hospital("New Hosp", "REG-010", status=HOSPITAL_PENDING)
        u = self.make_user("Hospital", hospital=h)
        self.login(self.bank)
        self.client.post(f"/hospital/{h.id}/status", data={"status": "Active"})
        h = db.session.get(Hospital, h.id)
        self.assertEqual(h.status, "Active")
        self.assertIsNotNone(h.verified_at)
        self.assertEqual(Notification.query.filter_by(user_id=u.id).count(), 1)
        self.client.post(f"/hospital/{h.id}/status", data={"status": "Suspended"})
        self.assertEqual(db.session.get(Hospital, h.id).status, "Suspended")
        self.assertEqual(self.client.post(f"/hospital/{h.id}/status", data={"status": "Bogus"}).status_code, 400)

    # ---- lifecycle -----------------------------------------------------------------
    def test_full_lifecycle_issue(self):
        self.raise_request(self.u1, units=3)
        req = BloodRequest.query.one()
        self.login(self.bank)
        self.client.post(f"/blood-requests/approve/{req.id}", data={"note": "Collect from counter 2"})
        self.logout()
        req = db.session.get(BloodRequest, req.id)
        self.assertEqual(req.status, "Issued")
        self.assertEqual(req.decision_note, "Collect from counter 2")
        issue = BloodIssue.query.one()
        self.assertEqual((issue.units, issue.blood_group, issue.component, issue.request_id), (3, "O+", "Whole Blood", req.id))
        # both hospital colleagues are told
        self.assertEqual(Notification.query.filter_by(user_id=self.u1.id, title="Blood issued").count(), 1)
        self.assertEqual(Notification.query.filter_by(user_id=self.u1b.id, title="Blood issued").count(), 1)
        self.assertEqual(Notification.query.filter_by(user_id=self.u2.id, title="Blood issued").count(), 0)
        self.login(self.u1)
        html = self.client.get(f"/hospital/requests/{req.id}").get_data(as_text=True)
        self.assertIn("Blood issued", html)
        self.assertIn("Print issue slip", html)
        self.assertIn("Collect from counter 2", html)

    def test_component_specific_request_uses_that_component_stock(self):
        self.add_stock("O+", 4, component="Platelets")
        self.raise_request(self.u1, component="Platelets", units=2)
        req = BloodRequest.query.one()
        self.login(self.bank)
        self.client.post(f"/blood-requests/approve/{req.id}")
        from app.models.inventory import Inventory
        plate = Inventory.query.filter_by(component="Platelets").one()
        whole = Inventory.query.filter_by(component="Whole Blood").one()
        self.assertEqual((plate.units, whole.units), (2, 10))
        self.assertEqual(BloodIssue.query.one().component, "Platelets")

    def test_insufficient_stock_sets_waiting_and_hospital_sees_it(self):
        self.raise_request(self.u1, blood_group="AB-", units=2)
        req = BloodRequest.query.one()
        self.login(self.bank)
        r = self.client.post(f"/blood-requests/approve/{req.id}")
        self.assertIn("/ai/recommend/", r.headers["Location"])
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Waiting for Donor")
        self.assertEqual(BloodIssue.query.count(), 0)
        self.logout()
        self.login(self.u1)
        self.assertIn("Waiting for stock", self.client.get(f"/hospital/requests/{req.id}").get_data(as_text=True))

    def test_rejection_requires_reason_and_hospital_sees_it(self):
        self.raise_request(self.u1)
        req = BloodRequest.query.one()
        self.login(self.bank)
        self.client.post(f"/blood-requests/reject/{req.id}", data={"note": ""})
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Pending")
        self.client.post(f"/blood-requests/reject/{req.id}", data={"note": "Patient already transfused"})
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Rejected")
        self.logout()
        self.login(self.u1)
        html = self.client.get(f"/hospital/requests/{req.id}").get_data(as_text=True)
        self.assertIn("Patient already transfused", html)
        self.assertIn("Patient already transfused",
                      Notification.query.filter_by(user_id=self.u1.id, title="Request rejected").one().message)

    def test_hospital_can_edit_and_cancel_open_request_only(self):
        self.raise_request(self.u1)
        req = BloodRequest.query.one()
        self.login(self.u1)
        r = self.client.post(f"/hospital/requests/{req.id}/edit", data=self.request_payload(units=5))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(db.session.get(BloodRequest, req.id).units, 5)
        self.client.post(f"/hospital/requests/{req.id}/cancel")
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Cancelled")
        # finished requests are frozen
        self.client.post(f"/hospital/requests/{req.id}/edit", data=self.request_payload(units=9))
        self.assertEqual(db.session.get(BloodRequest, req.id).units, 5)
        # staff can no longer approve a cancelled request
        self.logout()
        self.login(self.bank)
        self.client.post(f"/blood-requests/approve/{req.id}")
        self.assertEqual(BloodIssue.query.count(), 0)

    def test_issued_request_cannot_be_cancelled(self):
        self.raise_request(self.u1)
        req = BloodRequest.query.one()
        self.login(self.bank)
        self.client.post(f"/blood-requests/approve/{req.id}")
        self.logout()
        self.login(self.u1)
        self.client.post(f"/hospital/requests/{req.id}/cancel")
        self.assertEqual(db.session.get(BloodRequest, req.id).status, "Issued")

    def test_csv_export_only_contains_own_hospital_and_is_safe(self):
        self.raise_request(self.u1, patient_name="=HYPERLINK(\"http://evil\")")
        self.raise_request(self.u2, patient_name="Other Hospital Patient")
        self.login(self.u1)
        r = self.client.get("/hospital/requests/export.csv")
        text = r.get_data(as_text=True)
        self.assertEqual(r.mimetype, "text/csv")
        self.assertNotIn("Other Hospital Patient", text)
        self.assertIn("'=HYPERLINK", text)   # formula neutralised

    # ---- profile / onboarding ---------------------------------------------------
    def test_profile_update_cannot_change_name_or_registration(self):
        self.login(self.u1)
        r = self.client.post("/hospital/profile", data={
            "contact_person": "Dr New", "contact_number": "9123456780", "email": "new@city.example.com", "city": "Surat",
            "name": "HACKED", "registration_no": "HACKED"})
        self.assertEqual(r.status_code, 302)
        h = db.session.get(Hospital, self.h1.id)
        self.assertEqual((h.name, h.registration_no, h.city, h.contact_person), ("City Hospital", "REG-001", "Surat", "Dr New"))

    def test_unlinked_hospital_user_is_sent_to_setup_and_creates_pending_hospital(self):
        u = self.make_user("Hospital")
        self.login(u)
        self.assertIn("/hospital/setup", self.client.get("/hospital/dashboard").headers["Location"])
        r = self.client.post("/hospital/setup", data={"name": "Fresh Clinic", "registration_no": "reg-777", "city": "Rajkot"})
        self.assertEqual(r.status_code, 302)
        h = Hospital.query.filter_by(registration_no="REG-777").one()
        self.assertEqual(h.status, HOSPITAL_PENDING)
        self.assertEqual(db.session.get(User, u.id).hospital_id, h.id)
        self.assertEqual(Notification.query.filter_by(user_id=self.bank.id).count(), 1)

    # ---- registration & approval ----------------------------------------------
    def test_hospital_registration_creates_pending_hospital_and_inactive_user(self):
        data = {"full_name": "Dr Mehta", "email": "mehta@new.example.com", "phone": "9000011111", "password": PASSWORD,
                "confirm_password": PASSWORD, "role": "hospital", "hospital_name": "Sunrise Hospital",
                "registration_no": "sun-123", "hospital_city": "Vadodara"}
        r = self.client.post("/register", data=data)
        self.assertEqual(r.status_code, 302)
        u = User.query.filter_by(email="mehta@new.example.com").one()
        self.assertFalse(u.is_active)
        self.assertEqual(u.hospital.name, "Sunrise Hospital")
        self.assertEqual(u.hospital.status, HOSPITAL_PENDING)
        self.assertEqual(u.hospital.registration_no, "SUN-123")
        # cannot log in until approved
        self.assertEqual(self.login(u).status_code, 200)
        # admin approval verifies the hospital and unlocks the login
        self.login(self.admin)
        self.client.post(f"/admin/users/{u.id}/toggle")
        self.logout()
        u = db.session.get(User, u.id)
        self.assertTrue(u.is_active)
        self.assertEqual(u.hospital.status, "Active")
        self.assertEqual(self.login(u).status_code, 302)

    def test_hospital_registration_requires_hospital_details(self):
        data = {"full_name": "Dr Mehta", "email": "m@new.example.com", "phone": "9000011112", "password": PASSWORD,
                "confirm_password": PASSWORD, "role": "hospital"}
        r = self.client.post("/register", data=data)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(User.query.filter_by(email="m@new.example.com").count(), 0)

    def test_second_registration_with_same_reg_no_joins_existing_hospital(self):
        data = {"full_name": "Nurse Joy", "email": "joy@city.example.com", "phone": "9000011113", "password": PASSWORD,
                "confirm_password": PASSWORD, "role": "hospital", "hospital_name": "City Hospital",
                "registration_no": "reg-001", "hospital_city": "Ahmedabad"}
        self.client.post("/register", data=data)
        u = User.query.filter_by(email="joy@city.example.com").one()
        self.assertEqual(u.hospital_id, self.h1.id)
        self.assertEqual(Hospital.query.filter_by(registration_no="REG-001").count(), 1)
        self.assertFalse(u.is_active)

    def test_audit_trail_records_hospital_actions(self):
        self.raise_request(self.u1)
        actions = {a.action for a in AuditLog.query.all()}
        self.assertIn("request_created", actions)
        self.assertIn("login", actions)


class HospitalDeletionTests(BaseTestCase):
    def test_cannot_delete_hospital_with_requests(self):
        h = self.make_hospital()
        u = self.make_user("Hospital", hospital=h)
        admin = self.make_user("Admin")
        self.add_stock()
        self.login(u)
        self.client.post("/hospital/requests/new", data=self.request_payload())
        self.logout()
        self.login(admin)
        self.client.post(f"/hospital/delete/{h.id}")
        self.assertIsNotNone(db.session.get(Hospital, h.id))
