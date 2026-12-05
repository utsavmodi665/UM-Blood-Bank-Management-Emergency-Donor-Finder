"""Baseline schema (as created by the original application).

Existing databases that were created with ``db.create_all()`` already match this
revision. Mark them with ``flask --app run:app db stamp 0001_baseline`` and then run
``flask --app run:app db upgrade``. New databases simply run ``db upgrade``.

Revision ID: 0001_baseline
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def _ts():
    return [
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade():
    op.create_table(
        "roles",
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("description", sa.String(255)),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "users",
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(15)),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean()),
        sa.Column("role_id", sa.Integer(), nullable=False),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("phone"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
    )
    op.create_table(
        "blood_banks",
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("email", sa.String(120)),
        sa.Column("phone", sa.String(15)),
        sa.Column("city", sa.String(100)),
        sa.Column("address", sa.Text()),
        sa.Column("license_number", sa.String(100)),
        sa.Column("is_active", sa.Boolean()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("license_number"),
    )
    op.create_table(
        "hospitals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("registration_no", sa.String(100)),
        sa.Column("address", sa.Text()),
        sa.Column("city", sa.String(100)),
        sa.Column("contact_number", sa.String(20)),
        sa.Column("email", sa.String(120)),
        sa.Column("status", sa.String(20)),
        sa.Column("created_at", sa.DateTime()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("registration_no"),
    )
    op.create_table(
        "donors",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("gender", sa.String(10)),
        sa.Column("age", sa.Integer()),
        sa.Column("weight", sa.Float()),
        sa.Column("city", sa.String(100)),
        sa.Column("address", sa.Text()),
        sa.Column("available", sa.Boolean()),
        sa.Column("last_donation", sa.Date()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_table(
        "patients",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("age", sa.Integer()),
        sa.Column("gender", sa.String(10)),
        sa.Column("address", sa.Text()),
        sa.Column("city", sa.String(100)),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_table(
        "blood_requests",
        sa.Column("hospital_id", sa.Integer()),
        sa.Column("patient_name", sa.String(120), nullable=False),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("hospital_name", sa.String(150)),
        sa.Column("doctor_name", sa.String(120)),
        sa.Column("contact_number", sa.String(20)),
        sa.Column("priority", sa.String(20)),
        sa.Column("status", sa.String(20)),
        sa.Column("required_date", sa.Date()),
        sa.Column("remarks", sa.Text()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"]),
    )
    op.create_table(
        "blood_issue",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer()),
        sa.Column("patient_name", sa.String(120), nullable=False),
        sa.Column("hospital_name", sa.String(150)),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("component", sa.String(50), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("issued_by", sa.String(100)),
        sa.Column("issue_date", sa.DateTime()),
        sa.Column("status", sa.String(30)),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "inventory",
        sa.Column("blood_bank_id", sa.Integer(), nullable=False),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("component", sa.String(30)),
        sa.Column("units", sa.Integer()),
        sa.Column("expiry_date", sa.Date()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["blood_bank_id"], ["blood_banks.id"]),
    )
    op.create_table(
        "blood_stock",
        sa.Column("blood_bank_id", sa.Integer(), nullable=False),
        sa.Column("blood_group", sa.String(5), nullable=False),
        sa.Column("units", sa.Integer()),
        sa.Column("expiry_date", sa.Date()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["blood_bank_id"], ["blood_banks.id"]),
    )
    op.create_table(
        "donations",
        sa.Column("donor_id", sa.Integer(), nullable=False),
        sa.Column("blood_bank_id", sa.Integer(), nullable=False),
        sa.Column("donation_date", sa.Date()),
        sa.Column("units", sa.Integer()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["donor_id"], ["donors.id"]),
        sa.ForeignKeyConstraint(["blood_bank_id"], ["blood_banks.id"]),
    )
    op.create_table(
        "notifications",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(150)),
        sa.Column("message", sa.Text()),
        sa.Column("is_read", sa.Boolean()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_table(
        "feedback",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer()),
        sa.Column("comments", sa.Text()),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )


def downgrade():
    for table in (
        "feedback", "notifications", "donations", "blood_stock", "inventory",
        "blood_issue", "blood_requests", "patients", "donors", "hospitals",
        "blood_banks", "users", "roles",
    ):
        op.drop_table(table)
