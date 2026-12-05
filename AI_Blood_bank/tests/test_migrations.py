"""Schema migrations: fresh install and in-place upgrade of an existing (create_all-era) database."""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

LEGACY_SCHEMA = """
CREATE TABLE roles (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL UNIQUE, description VARCHAR(255), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE users (id INTEGER PRIMARY KEY, full_name VARCHAR(100) NOT NULL, email VARCHAR(120) NOT NULL UNIQUE, phone VARCHAR(15) UNIQUE, password_hash VARCHAR(255) NOT NULL, is_active BOOLEAN, role_id INTEGER NOT NULL REFERENCES roles(id), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE blood_banks (id INTEGER PRIMARY KEY, name VARCHAR(150) NOT NULL, email VARCHAR(120) UNIQUE, phone VARCHAR(15), city VARCHAR(100), address TEXT, license_number VARCHAR(100) UNIQUE, is_active BOOLEAN, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE hospitals (id INTEGER PRIMARY KEY, name VARCHAR(150) NOT NULL, registration_no VARCHAR(100) UNIQUE, address TEXT, city VARCHAR(100), contact_number VARCHAR(20), email VARCHAR(120), status VARCHAR(20), created_at DATETIME);
CREATE TABLE donors (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), blood_group VARCHAR(5) NOT NULL, gender VARCHAR(10), age INTEGER, weight FLOAT, city VARCHAR(100), address TEXT, available BOOLEAN, last_donation DATE, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE patients (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id), blood_group VARCHAR(5) NOT NULL, age INTEGER, gender VARCHAR(10), address TEXT, city VARCHAR(100), created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE blood_requests (id INTEGER PRIMARY KEY, hospital_id INTEGER REFERENCES hospitals(id), patient_name VARCHAR(120) NOT NULL, blood_group VARCHAR(5) NOT NULL, units INTEGER NOT NULL, hospital_name VARCHAR(150), doctor_name VARCHAR(120), contact_number VARCHAR(20), priority VARCHAR(20), status VARCHAR(20), required_date DATE, remarks TEXT, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE blood_issue (id INTEGER PRIMARY KEY, request_id INTEGER, patient_name VARCHAR(120) NOT NULL, hospital_name VARCHAR(150), blood_group VARCHAR(5) NOT NULL, component VARCHAR(50) NOT NULL, units INTEGER NOT NULL, issued_by VARCHAR(100), issue_date DATETIME, status VARCHAR(30));
CREATE TABLE inventory (id INTEGER PRIMARY KEY, blood_bank_id INTEGER NOT NULL REFERENCES blood_banks(id), blood_group VARCHAR(5) NOT NULL, component VARCHAR(30), units INTEGER, expiry_date DATE, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE blood_stock (id INTEGER PRIMARY KEY, blood_bank_id INTEGER NOT NULL REFERENCES blood_banks(id), blood_group VARCHAR(5) NOT NULL, units INTEGER, expiry_date DATE, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE donations (id INTEGER PRIMARY KEY, donor_id INTEGER NOT NULL REFERENCES donors(id), blood_bank_id INTEGER NOT NULL REFERENCES blood_banks(id), donation_date DATE, units INTEGER, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE notifications (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), title VARCHAR(150), message TEXT, is_read BOOLEAN, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
CREATE TABLE feedback (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), rating INTEGER, comments TEXT, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL);
INSERT INTO roles VALUES (1,'Admin','a','2024-01-01','2024-01-01'),(4,'Hospital','h','2024-01-01','2024-01-01');
INSERT INTO users VALUES (1,'Old Admin','old.admin@example.com','9000000001','hash',1,1,'2024-01-01','2024-01-01'),
                         (2,'Old Hospital User','old.hosp@example.com','9000000002','hash',1,4,'2024-01-01','2024-01-01');
INSERT INTO blood_banks VALUES (1,'UM Blood Bank',NULL,NULL,NULL,NULL,NULL,1,'2024-01-01','2024-01-01');
INSERT INTO hospitals VALUES (1,'Old General Hospital','OLD-1',NULL,'Surat',NULL,NULL,'Active','2024-01-01'),(2,'No Status Hospital','OLD-2',NULL,NULL,NULL,NULL,NULL,'2024-01-01');
INSERT INTO blood_requests VALUES (1,NULL,'Legacy Patient','O+',2,'Old General Hospital','Dr X','9','Normal','Pending',NULL,NULL,'2024-02-01','2024-02-01');
INSERT INTO blood_issue VALUES (1,999,'Legacy Patient','Old General Hospital','O+','Whole Blood',2,'Admin','2024-02-02','Issued');
INSERT INTO inventory VALUES (1,1,'O+','Whole Blood',7,'2030-01-01','2024-01-01','2024-01-01'),(2,1,'A+','Whole Blood',-3,'2030-01-01','2024-01-01','2024-01-01');
"""


def _app_for(db_file):
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["SECRET_KEY"] = "migration-test"
    # re-import config so the env var is picked up
    import importlib
    import app.config as cfg
    importlib.reload(cfg)
    from app import create_app
    return create_app(cfg.Config)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = (Path(self.tmp.name) / "m.db").as_posix()
        self._env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def test_fresh_database_upgrades_and_matches_models(self):
        app = _app_for(self.db)
        runner = app.test_cli_runner()
        res = runner.invoke(args=["init-db"])
        self.assertEqual(res.exit_code, 0, res.output)
        con = sqlite3.connect(self.db)
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        self.assertTrue({"users", "hospitals", "blood_requests", "audit_logs", "alembic_version"} <= tables)
        self.assertEqual(con.execute("select version_num from alembic_version").fetchone()[0], "0002_realworld")
        self.assertEqual(con.execute("select count(*) from roles").fetchone()[0], 5)
        # no drift between migrations and models
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        from app.extensions import db
        with app.app_context():
            ctx = MigrationContext.configure(db.engine.connect(), opts={"compare_type": False})
            diff = compare_metadata(ctx, db.metadata)
        self.assertEqual([d for d in diff if d[0] not in ("remove_table",)], [], diff)

    def test_init_db_is_idempotent_and_creates_admin_from_env(self):
        os.environ["SEED_ADMIN_PASSWORD"] = "Sup3rSecretPw"
        app = _app_for(self.db)
        runner = app.test_cli_runner()
        for _ in range(2):
            self.assertEqual(runner.invoke(args=["init-db"]).exit_code, 0)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("select count(*) from users").fetchone()[0], 1)
        self.assertNotIn("Sup3rSecretPw", con.execute("select password_hash from users").fetchone()[0])

    def test_legacy_database_is_stamped_upgraded_and_data_preserved(self):
        con = sqlite3.connect(self.db)
        con.executescript(LEGACY_SCHEMA)
        con.commit()
        con.close()
        app = _app_for(self.db)
        res = app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(res.exit_code, 0, res.output)
        self.assertIn("Existing un-versioned database detected", res.output)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("select email from users order by id").fetchall(),
                         [("old.admin@example.com",), ("old.hosp@example.com",)])
        self.assertEqual(con.execute("select patient_name, component, hospital_id from blood_requests").fetchone(),
                         ("Legacy Patient", "Whole Blood", None))
        # negative stock was repaired, orphan issue link cleared, status-less hospital defaulted
        self.assertEqual(con.execute("select units from inventory where id=2").fetchone()[0], 0)
        self.assertIsNone(con.execute("select request_id from blood_issue").fetchone()[0])
        self.assertEqual(con.execute("select status from hospitals where id=2").fetchone()[0], "Active")
        self.assertEqual(con.execute("select failed_login_count from users where id=1").fetchone()[0], 0)
        self.assertEqual(con.execute("select count(*) from audit_logs").fetchone()[0], 0)

    def test_legacy_hospital_user_is_routed_to_setup_after_upgrade(self):
        con = sqlite3.connect(self.db)
        con.executescript(LEGACY_SCHEMA)
        con.commit()
        con.close()
        app = _app_for(self.db)
        app.test_cli_runner().invoke(args=["init-db"])
        from app.extensions import db
        from app.models.user import User
        with app.app_context():
            u = User.query.filter_by(email="old.hosp@example.com").one()
            u.set_password("LegacyPass123")
            db.session.commit()
        client = app.test_client()
        app.config["WTF_CSRF_ENABLED"] = False
        r = client.post("/login", data={"email": "old.hosp@example.com", "password": "LegacyPass123"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/hospital/dashboard", r.headers["Location"])
        self.assertIn("/hospital/setup", client.get("/hospital/dashboard").headers["Location"])
        self.assertEqual(client.get("/hospital/setup").status_code, 200)

    def test_downgrade_then_upgrade_roundtrip(self):
        app = _app_for(self.db)
        app.test_cli_runner().invoke(args=["init-db"])
        from flask_migrate import downgrade, upgrade
        with app.app_context():
            downgrade(revision="0001_baseline")
            upgrade()
