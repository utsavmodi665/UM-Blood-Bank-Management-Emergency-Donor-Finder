import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import create_app
from app.cli import ensure_reference_data
from app.config import Config
from app.extensions import db
from app.hospital.models import HOSPITAL_ACTIVE, Hospital
from app.models.blood_bank import BloodBank
from app.models.donor import Donor
from app.models.inventory import Inventory
from app.models.role import Role
from app.models.user import User

PASSWORD = "Passw0rdTest"


class BaseTestCase(unittest.TestCase):
    csrf = False
    config_overrides = {}

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test.db"
        overrides = dict(self.config_overrides)
        csrf = self.csrf

        class TestConfig(Config):
            TESTING = True
            SECRET_KEY = "test-secret-key"
            WTF_CSRF_ENABLED = csrf
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path.as_posix()}"
            MAIL_SUPPRESS_SEND = True
            MAIL_USERNAME = None
            MAIL_PASSWORD = None

        for key, value in overrides.items():
            setattr(TestConfig, key, value)

        self.app = create_app(TestConfig)
        # The test keeps one app context open; Flask-WTF caches the token on `g`. Production has a new
        # context per request, so drop the cache before each request to behave the same way.
        from flask import g

        def _drop_cached_csrf():
            g.pop("csrf_token", None)   # must return None, otherwise Flask treats it as the response

        self.app.before_request(_drop_cached_csrf)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        ensure_reference_data()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()
        self.temp_dir.cleanup()

    # ---- factories -----------------------------------------------------
    def make_user(self, role, email=None, active=True, hospital=None, phone=None, name=None):
        role_obj = Role.query.filter_by(name=role).first()
        n = User.query.count() + 1
        user = User(full_name=name or f"{role} user {n}", email=email or f"{role.replace(' ', '')}{n}@example.com",
                    phone=phone or f"98{n:08d}", role_id=role_obj.id, is_active=active, password_hash="x",
                    hospital_id=hospital.id if hospital else None)
        user.set_password(PASSWORD)
        db.session.add(user)
        db.session.commit()
        return user

    def make_hospital(self, name="City Hospital", reg="REG-001", status=HOSPITAL_ACTIVE):
        h = Hospital(name=name, registration_no=reg, city="Ahmedabad", status=status,
                     contact_number="9876543210", email=f"{reg.lower()}@example.com")
        db.session.add(h)
        db.session.commit()
        return h

    def add_stock(self, group="O+", units=10, component="Whole Blood", days=20):
        bank = BloodBank.query.first()
        item = Inventory(blood_bank_id=bank.id, blood_group=group, component=component, units=units,
                         expiry_date=date.today() + timedelta(days=days))
        db.session.add(item)
        db.session.commit()
        return item

    def make_donor(self, user=None, group="O+", last_donation=None, **kw):
        user = user or self.make_user("Donor")
        d = Donor(user_id=user.id, blood_group=group, gender="Male", age=30, weight=70.0, city="Ahmedabad",
                  available=True, last_donation=last_donation, **kw)
        db.session.add(d)
        db.session.commit()
        return d

    # ---- http helpers --------------------------------------------------
    def login(self, user, password=PASSWORD, client=None, follow=False):
        client = client or self.client
        return client.post("/login", data={"email": user.email, "password": password}, follow_redirects=follow)

    def logout(self):
        return self.client.post("/logout")

    def request_payload(self, **kw):
        data = {"patient_name": "Ravi Patel", "blood_group": "O+", "component": "Whole Blood", "units": 2,
                "priority": "Normal", "doctor_name": "Dr Shah", "contact_number": "9876543210",
                "remarks": "Surgery", "hospital_name": "Some Hospital"}
        data.update(kw)
        return data
