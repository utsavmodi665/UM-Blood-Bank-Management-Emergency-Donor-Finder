"""Real-world upgrade: login throttling, request ownership, donation tracking,
audit log, integrity constraints and indexes.

Revision ID: 0002_realworld
Revises: 0001_baseline
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_realworld"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    # ---- data clean-up so the new constraints can be applied safely ----------
    op.execute("UPDATE inventory SET units = 0 WHERE units IS NOT NULL AND units < 0")
    op.execute(
        "UPDATE blood_issue SET request_id = NULL "
        "WHERE request_id IS NOT NULL AND request_id NOT IN (SELECT id FROM blood_requests)"
    )

    # ---- users ------------------------------------------------------------
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("failed_login_count", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("locked_until", sa.DateTime()))
        b.add_column(sa.Column("last_login_at", sa.DateTime()))
        b.add_column(sa.Column("hospital_id", sa.Integer()))
        b.create_index("ix_users_role_id", ["role_id"])
        b.create_index("ix_users_hospital_id", ["hospital_id"])
        b.create_foreign_key("fk_users_hospital_id_hospitals", "hospitals", ["hospital_id"], ["id"], ondelete="SET NULL")

    # ---- hospitals ----------------------------------------------------------
    with op.batch_alter_table("hospitals") as b:
        b.add_column(sa.Column("contact_person", sa.String(100)))
        b.add_column(sa.Column("emergency_contact", sa.String(20)))
        b.add_column(sa.Column("verified_at", sa.DateTime()))
    # hospitals that already exist were created by staff, so treat them as verified
    op.execute("UPDATE hospitals SET status = 'Active' WHERE status IS NULL")

    # ---- blood_requests ---------------------------------------------------
    with op.batch_alter_table("blood_requests") as b:
        b.add_column(sa.Column("created_by_id", sa.Integer()))
        b.add_column(sa.Column("component", sa.String(30), nullable=False, server_default="Whole Blood"))
        b.add_column(sa.Column("decision_note", sa.String(300)))
        b.add_column(sa.Column("decided_by_id", sa.Integer()))
        b.add_column(sa.Column("decided_at", sa.DateTime()))
        b.create_foreign_key(
            "fk_blood_requests_decided_by_id_users", "users", ["decided_by_id"], ["id"], ondelete="SET NULL"
        )
        b.create_index("ix_blood_requests_hospital_id", ["hospital_id"])
        b.create_foreign_key(
            "fk_blood_requests_created_by_id_users", "users", ["created_by_id"], ["id"], ondelete="SET NULL"
        )
        b.create_index("ix_blood_requests_blood_group", ["blood_group"])
        b.create_index("ix_blood_requests_status", ["status"])
        b.create_index("ix_blood_requests_created_by_id", ["created_by_id"])

    # ---- blood_issue ------------------------------------------------------
    with op.batch_alter_table("blood_issue") as b:
        b.create_foreign_key(
            "fk_blood_issue_request_id_blood_requests", "blood_requests", ["request_id"], ["id"], ondelete="SET NULL"
        )
        b.create_index("ix_blood_issue_request_id", ["request_id"])
        b.create_index("ix_blood_issue_issue_date", ["issue_date"])

    # ---- inventory --------------------------------------------------------
    with op.batch_alter_table("inventory") as b:
        b.create_check_constraint("ck_inventory_units_nonnegative", "units >= 0")
        b.create_index(
            "ix_inventory_group_component_expiry", ["blood_group", "component", "expiry_date"]
        )

    # ---- donations --------------------------------------------------------
    with op.batch_alter_table("donations") as b:
        b.add_column(sa.Column("component", sa.String(30), server_default="Whole Blood"))
        b.add_column(sa.Column("recorded_by_id", sa.Integer()))
        b.add_column(sa.Column("notes", sa.String(300)))
        b.create_foreign_key(
            "fk_donations_recorded_by_id_users", "users", ["recorded_by_id"], ["id"], ondelete="SET NULL"
        )
        b.create_index("ix_donations_donor_id", ["donor_id"])
        b.create_index("ix_donations_donation_date", ["donation_date"])

    # ---- notifications ----------------------------------------------------
    with op.batch_alter_table("notifications") as b:
        b.create_index("ix_notifications_user_id", ["user_id"])

    # ---- audit_logs -------------------------------------------------------
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.Integer()),
        sa.Column("user_email", sa.String(120)),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("entity", sa.String(60)),
        sa.Column("entity_id", sa.String(40)),
        sa.Column("details", sa.String(500)),
        sa.Column("ip_address", sa.String(45)),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_audit_logs_user_id_users", ondelete="SET NULL"),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])


def downgrade():
    op.drop_table("audit_logs")
    with op.batch_alter_table("notifications") as b:
        b.drop_index("ix_notifications_user_id")
    with op.batch_alter_table("donations") as b:
        b.drop_index("ix_donations_donation_date")
        b.drop_index("ix_donations_donor_id")
        b.drop_constraint("fk_donations_recorded_by_id_users", type_="foreignkey")
        b.drop_column("notes")
        b.drop_column("recorded_by_id")
        b.drop_column("component")
    with op.batch_alter_table("inventory") as b:
        b.drop_index("ix_inventory_group_component_expiry")
        b.drop_constraint("ck_inventory_units_nonnegative", type_="check")
    with op.batch_alter_table("blood_issue") as b:
        b.drop_index("ix_blood_issue_issue_date")
        b.drop_index("ix_blood_issue_request_id")
        b.drop_constraint("fk_blood_issue_request_id_blood_requests", type_="foreignkey")
    with op.batch_alter_table("blood_requests") as b:
        b.drop_index("ix_blood_requests_hospital_id")
        b.drop_constraint("fk_blood_requests_decided_by_id_users", type_="foreignkey")
        b.drop_column("decided_at")
        b.drop_column("decided_by_id")
        b.drop_column("decision_note")
        b.drop_column("component")
        b.drop_index("ix_blood_requests_created_by_id")
        b.drop_index("ix_blood_requests_status")
        b.drop_index("ix_blood_requests_blood_group")
        b.drop_constraint("fk_blood_requests_created_by_id_users", type_="foreignkey")
        b.drop_column("created_by_id")
    with op.batch_alter_table("hospitals") as b:
        b.drop_column("verified_at")
        b.drop_column("emergency_contact")
        b.drop_column("contact_person")
    with op.batch_alter_table("users") as b:
        b.drop_constraint("fk_users_hospital_id_hospitals", type_="foreignkey")
        b.drop_index("ix_users_hospital_id")
        b.drop_column("hospital_id")
        b.drop_index("ix_users_role_id")
        b.drop_column("last_login_at")
        b.drop_column("locked_until")
        b.drop_column("failed_login_count")
