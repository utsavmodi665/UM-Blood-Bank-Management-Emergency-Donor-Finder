"""Command-line helpers: database initialisation, admin creation, demo data."""
import secrets
import string

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import inspect

from app.extensions import db

ROLES = [
    ("Admin", "System Administrator"),
    ("Donor", "Blood Donor"),
    ("Patient", "Patient User"),
    ("Hospital", "Hospital User"),
    ("Blood Bank", "Blood Bank User"),
]


def ensure_reference_data():
    """Create roles and the default blood bank if they are missing (idempotent)."""
    from app.models.blood_bank import BloodBank
    from app.models.role import Role

    for name, description in ROLES:
        if not Role.query.filter_by(name=name).first():
            db.session.add(Role(name=name, description=description))
    db.session.commit()
    if not BloodBank.query.first():
        db.session.add(BloodBank(name="UM Blood Bank", is_active=True))
        db.session.commit()


def create_admin_user(email, password, full_name="System Administrator"):
    from app.models.role import Role
    from app.models.user import User

    email = email.strip().lower()
    existing = User.query.filter_by(email=email).first()
    if existing:
        return existing, False
    role = Role.query.filter_by(name="Admin").first()
    user = User(full_name=full_name, email=email, role_id=role.id, is_active=True, password_hash="x")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user, True


def upgrade_database():
    """Run migrations. Databases created by the old ``create_all`` are stamped first."""
    from flask_migrate import stamp, upgrade

    tables = set(inspect(db.engine).get_table_names())
    if "alembic_version" not in tables and "users" in tables:
        click.echo("Existing un-versioned database detected - marking it as revision 0001_baseline (data is kept).")
        stamp(revision="0001_baseline")
    upgrade()


def register_cli(app):
    @app.cli.command("init-db")
    @click.option("--admin-email", default=None, help="Admin e-mail (default: SEED_ADMIN_EMAIL).")
    @with_appcontext
    def init_db(admin_email):
        """Create/upgrade the schema, seed roles + default blood bank, optionally create the admin."""
        upgrade_database()
        ensure_reference_data()
        password = current_app.config.get("SEED_ADMIN_PASSWORD")
        email = admin_email or current_app.config.get("SEED_ADMIN_EMAIL")
        if password:
            _, created = create_admin_user(email, password)
            click.echo(f"Admin {email}: {'created' if created else 'already exists (password unchanged)'}.")
        else:
            click.echo("No SEED_ADMIN_PASSWORD set - run `flask --app run:app create-admin` to create an admin.")
        click.echo("Database ready.")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", default="System Administrator", show_default=True)
    @click.password_option()
    @with_appcontext
    def create_admin(email, name, password):
        """Create an administrator account."""
        from app.auth.forms import password_problem

        problem = password_problem(password)
        if problem:
            raise click.ClickException(problem)
        ensure_reference_data()
        _, created = create_admin_user(email, password, name)
        click.echo("Admin created." if created else "An account with that e-mail already exists.")

    @app.cli.command("seed-demo")
    @with_appcontext
    def seed_demo():
        """Insert sample users/donors/stock for demos (refused in production)."""
        if current_app.config.get("IS_PRODUCTION"):
            raise click.ClickException("seed-demo is disabled when APP_ENV=production.")
        from datetime import date, timedelta

        from app.models.blood_bank import BloodBank
        from app.models.donor import Donor
        from app.models.inventory import Inventory
        from app.models.role import Role
        from app.models.user import User

        ensure_reference_data()
        alphabet = string.ascii_letters + string.digits
        password = "Demo" + "".join(secrets.choice(alphabet) for _ in range(10)) + "1"
        bank = BloodBank.query.first()
        groups = ["A+", "B+", "O+", "O-", "AB+", "A-"]
        made = 0
        for i, group in enumerate(groups, start=1):
            email = f"demo.donor{i}@example.com"
            if User.query.filter_by(email=email).first():
                continue
            user = User(full_name=f"Demo Donor {i}", email=email, phone=f"90000000{i:02d}",
                        role_id=Role.query.filter_by(name="Donor").first().id, is_active=True, password_hash="x")
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            db.session.add(Donor(user_id=user.id, blood_group=group, gender="Male", age=25 + i, weight=60 + i,
                                 city="Demo City", available=True, last_donation=date.today() - timedelta(days=120)))
            db.session.add(Inventory(blood_bank_id=bank.id, blood_group=group, component="Whole Blood",
                                     units=3 + i, expiry_date=date.today() + timedelta(days=20 + i)))
            made += 1
        db.session.commit()
        click.echo(f"Created {made} demo donors with stock. Demo password (shown once): {password}")
