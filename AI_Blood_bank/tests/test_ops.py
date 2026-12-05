"""Operational behaviour: production safety checks, CLI commands, e-mail cooldown."""
import unittest
from unittest import mock

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.user import User
from tests.base import BaseTestCase


class ProductionGuardTests(unittest.TestCase):
    def make(self, **attrs):
        class C(Config):
            TESTING = True
            SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

        for k, v in attrs.items():
            setattr(C, k, v)
        return create_app(C)

    def test_production_requires_secret_key(self):
        with self.assertRaises(RuntimeError):
            self.make(IS_PRODUCTION=True, SECRET_KEY=None, DEBUG=False)

    def test_production_rejects_debug(self):
        with self.assertRaises(RuntimeError):
            self.make(IS_PRODUCTION=True, SECRET_KEY="x" * 40, DEBUG=True)

    def test_production_ok_with_secret_and_no_debug(self):
        self.assertIsNotNone(self.make(IS_PRODUCTION=True, SECRET_KEY="x" * 40, DEBUG=False))

    def test_development_gets_temporary_key(self):
        app = self.make(IS_PRODUCTION=False, SECRET_KEY=None)
        self.assertTrue(app.config["SECRET_KEY"])


class CliTests(BaseTestCase):
    def test_seed_demo_creates_donors_and_stock_without_hardcoded_password(self):
        runner = self.app.test_cli_runner()
        res = runner.invoke(args=["seed-demo"])
        self.assertEqual(res.exit_code, 0, res.output)
        self.assertEqual(Donor.query.count(), 6)
        self.assertIn("Demo password", res.output)
        self.assertEqual(runner.invoke(args=["seed-demo"]).exit_code, 0)   # idempotent
        self.assertEqual(Donor.query.count(), 6)

    def test_seed_demo_refused_in_production(self):
        self.app.config["IS_PRODUCTION"] = True
        res = self.app.test_cli_runner().invoke(args=["seed-demo"])
        self.assertNotEqual(res.exit_code, 0)
        self.assertEqual(Donor.query.count(), 0)

    def test_create_admin_enforces_password_policy(self):
        runner = self.app.test_cli_runner()
        bad = runner.invoke(args=["create-admin", "--email", "a@example.com"], input="weak\nweak\n")
        self.assertNotEqual(bad.exit_code, 0)
        self.assertEqual(User.query.count(), 0)
        ok = runner.invoke(args=["create-admin", "--email", "a@example.com"], input="GoodPass123\nGoodPass123\n")
        self.assertEqual(ok.exit_code, 0, ok.output)
        self.assertEqual(User.query.one().role.name, "Admin")


class EmailCooldownTests(BaseTestCase):
    def test_donor_is_not_emailed_twice_for_same_request(self):
        admin = self.make_user("Admin")
        donor = self.make_donor()
        req = BloodRequest(patient_name="P Q", blood_group="O+", units=1, hospital_name="H",
                           created_by_id=admin.id, status="Waiting for Donor")
        db.session.add(req)
        db.session.commit()
        self.login(admin)
        with mock.patch("app.services.email_service.EmailService.is_configured", return_value=True), \
                mock.patch("app.services.email_service.mail.send") as send:
            self.client.post(f"/ai/send-email/{donor.id}/{req.id}")
            self.client.post(f"/ai/send-email/{donor.id}/{req.id}")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(AuditLog.query.filter_by(action="donor_contacted").count(), 1)

    def test_email_body_omits_patient_name(self):
        from app.services.email_service import EmailService
        admin = self.make_user("Admin")
        donor = self.make_donor()
        req = BloodRequest(patient_name="Secret Patient", blood_group="O+", units=1, hospital_name="City Hospital",
                           created_by_id=admin.id, priority="High")
        db.session.add(req)
        db.session.commit()
        with mock.patch("app.services.email_service.EmailService.is_configured", return_value=True), \
                mock.patch("app.services.email_service.mail.send") as send:
            EmailService.send_donor_email(donor, req)
        body = send.call_args[0][0].body
        self.assertNotIn("Secret Patient", body)
        self.assertIn("City Hospital", body)

    def test_smtp_failure_is_reported_without_leaking_details(self):
        admin = self.make_user("Admin")
        donor = self.make_donor()
        req = BloodRequest(patient_name="P Q", blood_group="O+", units=1, hospital_name="H", created_by_id=admin.id)
        db.session.add(req)
        db.session.commit()
        self.login(admin)
        with mock.patch("app.services.email_service.EmailService.is_configured", return_value=True), \
                mock.patch("app.services.email_service.mail.send", side_effect=OSError("smtp password=SECRET123 refused")):
            r = self.client.post(f"/ai/send-email/{donor.id}/{req.id}", follow_redirects=True)
        text = r.get_data(as_text=True)
        self.assertIn("could not be sent", text)
        self.assertNotIn("SECRET123", text)
        self.assertEqual(AuditLog.query.filter_by(action="donor_contacted").count(), 0)
