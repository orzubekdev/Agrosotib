"""communication_chat_notifications_support

Revision ID: a8c0e2f4b6d8
Revises: f4a6c8b0d2e4
Create Date: 2026-08-29 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a8c0e2f4b6d8"
down_revision: str | None = "f4a6c8b0d2e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONVERSATION_TYPE_VALUES = ["BUYER_FARMER", "BUYER_DRIVER", "FARMER_DRIVER", "SUPPORT"]
CONVERSATION_STATUS_VALUES = ["ACTIVE", "READ_ONLY", "CLOSED"]
CONVERSATION_PARTICIPANT_ROLE_VALUES = ["BUYER", "FARMER", "DRIVER", "ADMIN"]
MESSAGE_TYPE_VALUES = ["TEXT", "IMAGE", "FILE", "LOCATION", "SYSTEM"]
MESSAGE_REPORT_REASON_VALUES = ["SPAM", "HARASSMENT", "FRAUD", "INAPPROPRIATE", "OTHER"]
NOTIFICATION_STATUS_VALUES = ["PENDING", "SENT", "DELIVERED", "FAILED", "READ"]
NOTIFICATION_CHANNEL_VALUES = ["IN_APP", "PUSH", "SMS", "EMAIL", "TELEGRAM"]
LANGUAGE_VALUES = ["UZ", "RU", "EN"]
ANNOUNCEMENT_TARGET_VALUES = ["BUYERS", "FARMERS", "DRIVERS", "ALL"]
EMAIL_TOKEN_PURPOSE_VALUES = ["EMAIL_VERIFICATION", "PASSWORD_RESET"]

NEW_NOTIFICATION_TYPE_VALUES_ADDED = ["SECURITY_ALERT", "SYSTEM_ANNOUNCEMENT"]

# The full notification_type enum as it existed immediately before this
# migration (Phase 13's f4a6c8b0d2e4 state) — needed for the downgrade
# rebuild.
NOTIFICATION_TYPE_VALUES_BEFORE = [
    "ORDER_CREATED",
    "ORDER_CONFIRMED",
    "ORDER_CANCELLED",
    "ORDER_READY",
    "ORDER_COMPLETED",
    "NEW_ORDER",
    "FARMER_ACCEPTED",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "ORDER_PICKED_UP",
    "ORDER_IN_TRANSIT",
    "ORDER_DELIVERED",
    "PAYMENT_COMPLETED",
    "PAYMENT_SUCCESS",
    "PAYMENT_FAILED",
    "NEW_DRIVER_JOB",
    "JOB_CANCELLED",
    "JOB_UPDATED",
    "DELIVERY_REMINDER",
    "DELIVERY_DELAY_WARNING",
    "REFUND_REQUESTED",
    "REFUND_COMPLETED",
    "REFUND_FAILED",
    "EARNING_CREATED",
    "PAYOUT_CREATED",
    "PAYOUT_COMPLETED",
    "PAYOUT_FAILED",
    "SUPPORT_REPLY",
    "SYSTEM_ALERT",
    "PRODUCT_BACK_IN_STOCK",
    "NEW_CHAT_MESSAGE",
    "NO_DRIVER_AVAILABLE",
]

# Full enum as of *this* migration — used only to reference the
# already-widened notification_type in new columns below (create_type=False,
# so this never re-creates the type, just describes it to SQLAlchemy).
NOTIFICATION_TYPE_VALUES_CURRENT = (
    NOTIFICATION_TYPE_VALUES_BEFORE + NEW_NOTIFICATION_TYPE_VALUES_ADDED
)

# Needed only to recreate support_ticket_messages (dropped in upgrade()) on
# downgrade — matches d0f2a4b6c8e0's original definition.
SUPPORT_MESSAGE_SENDER_TYPE_VALUES = ["USER", "ADMIN"]


def upgrade() -> None:
    bind = op.get_bind()

    # --- widen notification_type -------------------------------------------
    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    # --- new enum types ------------------------------------------------------
    conversation_type = postgresql.ENUM(*CONVERSATION_TYPE_VALUES, name="conversation_type")
    conversation_type.create(bind, checkfirst=True)
    conversation_status = postgresql.ENUM(*CONVERSATION_STATUS_VALUES, name="conversation_status")
    conversation_status.create(bind, checkfirst=True)
    conversation_participant_role = postgresql.ENUM(
        *CONVERSATION_PARTICIPANT_ROLE_VALUES, name="conversation_participant_role"
    )
    conversation_participant_role.create(bind, checkfirst=True)
    message_type = postgresql.ENUM(*MESSAGE_TYPE_VALUES, name="message_type")
    message_type.create(bind, checkfirst=True)
    message_report_reason = postgresql.ENUM(
        *MESSAGE_REPORT_REASON_VALUES, name="message_report_reason"
    )
    message_report_reason.create(bind, checkfirst=True)
    notification_status = postgresql.ENUM(*NOTIFICATION_STATUS_VALUES, name="notification_status")
    notification_status.create(bind, checkfirst=True)
    notification_channel = postgresql.ENUM(
        *NOTIFICATION_CHANNEL_VALUES, name="notification_channel"
    )
    notification_channel.create(bind, checkfirst=True)
    language = postgresql.ENUM(*LANGUAGE_VALUES, name="language")
    language.create(bind, checkfirst=True)
    announcement_target = postgresql.ENUM(*ANNOUNCEMENT_TARGET_VALUES, name="announcement_target")
    announcement_target.create(bind, checkfirst=True)
    email_token_purpose = postgresql.ENUM(*EMAIL_TOKEN_PURPOSE_VALUES, name="email_token_purpose")
    email_token_purpose.create(bind, checkfirst=True)

    # --- conversations / conversation_participants / messages ---------------
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "type",
            postgresql.ENUM(*CONVERSATION_TYPE_VALUES, name="conversation_type", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "delivery_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                *CONVERSATION_STATUS_VALUES, name="conversation_status", create_type=False
            ),
            nullable=False,
            server_default="ACTIVE",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_conversations_type", "conversations", ["type"])
    op.create_index("ix_conversations_order_id", "conversations", ["order_id"])
    op.create_index("ix_conversations_delivery_id", "conversations", ["delivery_id"])
    op.create_index("ix_conversations_status", "conversations", ["status"])

    op.create_table(
        "conversation_participants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            postgresql.ENUM(
                *CONVERSATION_PARTICIPANT_ROLE_VALUES,
                name="conversation_participant_role",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_conversation_participants_conversation_id",
        "conversation_participants",
        ["conversation_id"],
    )
    op.create_index(
        "ix_conversation_participants_user_id", "conversation_participants", ["user_id"]
    )

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_type",
            postgresql.ENUM(*MESSAGE_TYPE_VALUES, name="message_type", create_type=False),
            nullable=False,
            server_default="TEXT",
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "reply_to_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("client_message_id", sa.Text(), nullable=True),
        sa.Column("message_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "conversation_id", "client_message_id", name="uq_messages_conversation_client_id"
        ),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_index("ix_messages_sender_id", "messages", ["sender_id"])
    op.create_index("ix_messages_created_at", "messages", ["created_at"])

    op.create_table(
        "message_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_message_attachments_message_id", "message_attachments", ["message_id"])

    op.create_table(
        "message_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reporter_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reason",
            postgresql.ENUM(
                *MESSAGE_REPORT_REASON_VALUES, name="message_report_reason", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_message_reports_message_id", "message_reports", ["message_id"])

    op.create_table(
        "user_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "blocker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "blocked_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("blocker_id", "blocked_id", name="uq_user_blocks_pair"),
    )
    op.create_index("ix_user_blocks_blocker_id", "user_blocks", ["blocker_id"])
    op.create_index("ix_user_blocks_blocked_id", "user_blocks", ["blocked_id"])

    # --- notification_type_preferences / templates / announcements ----------
    op.create_table(
        "notification_type_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "notification_type",
            postgresql.ENUM(
                *NOTIFICATION_TYPE_VALUES_CURRENT, name="notification_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=True),
        sa.Column("push_enabled", sa.Boolean(), nullable=True),
        sa.Column("email_enabled", sa.Boolean(), nullable=True),
        sa.Column("sms_enabled", sa.Boolean(), nullable=True),
        sa.UniqueConstraint(
            "user_id", "notification_type", name="uq_notification_type_preferences_user_type"
        ),
    )
    op.create_index(
        "ix_notification_type_preferences_user_id", "notification_type_preferences", ["user_id"]
    )

    op.create_table(
        "notification_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "type",
            postgresql.ENUM(
                *NOTIFICATION_TYPE_VALUES_CURRENT, name="notification_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "language",
            postgresql.ENUM(*LANGUAGE_VALUES, name="language", create_type=False),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("variables", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("type", "language", name="uq_notification_templates_type_language"),
    )

    op.create_table(
        "announcements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "target",
            postgresql.ENUM(
                *ANNOUNCEMENT_TARGET_VALUES, name="announcement_target", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_announcements_scheduled_at", "announcements", ["scheduled_at"])
    op.create_index("ix_announcements_sent_at", "announcements", ["sent_at"])

    op.create_table(
        "email_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "admin_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "purpose",
            postgresql.ENUM(
                *EMAIL_TOKEN_PURPOSE_VALUES, name="email_token_purpose", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_email_tokens_token_hash", "email_tokens", ["token_hash"])

    op.create_table(
        "support_ticket_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("support_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_support_ticket_notes_ticket_id", "support_ticket_notes", ["ticket_id"])

    # --- retire delivery_messages / support_ticket_messages -----------------
    # (Phase 13's per-delivery chat and Phase 11's support-ticket thread are
    # both superseded by conversations/messages — docs/database.md §17.)
    op.drop_index("ix_delivery_messages_delivery_request_created", table_name="delivery_messages")
    op.drop_table("delivery_messages")
    op.drop_index("ix_support_ticket_messages_ticket_id", table_name="support_ticket_messages")
    op.drop_table("support_ticket_messages")

    # --- existing tables: additive columns -----------------------------------
    op.add_column(
        "notifications",
        sa.Column(
            "channel",
            postgresql.ENUM(
                *NOTIFICATION_CHANNEL_VALUES, name="notification_channel", create_type=False
            ),
            nullable=False,
            server_default="IN_APP",
        ),
    )
    op.add_column(
        "notifications",
        sa.Column(
            "status",
            postgresql.ENUM(
                *NOTIFICATION_STATUS_VALUES, name="notification_status", create_type=False
            ),
            nullable=False,
            server_default="SENT",
        ),
    )

    op.add_column("users", sa.Column("email", sa.String(255), nullable=True))
    op.create_index(
        "uq_users_email",
        "users",
        ["email"],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )
    op.add_column(
        "users",
        sa.Column("is_email_verified", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "users",
        sa.Column(
            "preferred_language",
            postgresql.ENUM(*LANGUAGE_VALUES, name="language", create_type=False),
            nullable=False,
            server_default="UZ",
        ),
    )

    op.add_column("support_tickets", sa.Column("ticket_number", sa.String(20), nullable=True))
    op.execute(
        "UPDATE support_tickets SET ticket_number = 'TKT-' || UPPER(SUBSTRING(id::text, 1, 10)) "
        "WHERE ticket_number IS NULL"
    )
    op.alter_column("support_tickets", "ticket_number", nullable=False)
    op.create_unique_constraint(
        "uq_support_tickets_ticket_number", "support_tickets", ["ticket_number"]
    )
    op.add_column(
        "support_tickets",
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_unique_constraint(
        "uq_support_tickets_conversation_id", "support_tickets", ["conversation_id"]
    )
    op.add_column(
        "support_tickets", sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "support_tickets", sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index("ix_support_tickets_sla_due_at", "support_tickets", ["sla_due_at"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_support_tickets_sla_due_at", table_name="support_tickets")
    op.drop_column("support_tickets", "escalated_at")
    op.drop_column("support_tickets", "sla_due_at")
    op.drop_constraint("uq_support_tickets_conversation_id", "support_tickets", type_="unique")
    op.drop_column("support_tickets", "conversation_id")
    op.drop_constraint("uq_support_tickets_ticket_number", "support_tickets", type_="unique")
    op.drop_column("support_tickets", "ticket_number")

    op.drop_column("users", "preferred_language")
    op.drop_column("users", "is_email_verified")
    op.drop_index("uq_users_email", table_name="users")
    op.drop_column("users", "email")

    op.drop_column("notifications", "status")
    op.drop_column("notifications", "channel")

    # --- recreate delivery_messages / support_ticket_messages ---------------
    op.create_table(
        "support_ticket_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("support_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_type",
            postgresql.ENUM(
                *SUPPORT_MESSAGE_SENDER_TYPE_VALUES,
                name="support_message_sender_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "sender_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_support_ticket_messages_ticket_id", "support_ticket_messages", ["ticket_id"]
    )

    op.create_table(
        "delivery_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "delivery_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_delivery_messages_delivery_request_created",
        "delivery_messages",
        ["delivery_request_id", "created_at"],
    )

    # --- drop Phase 14 tables -------------------------------------------------
    op.drop_index("ix_support_ticket_notes_ticket_id", table_name="support_ticket_notes")
    op.drop_table("support_ticket_notes")

    op.drop_index("ix_email_tokens_token_hash", table_name="email_tokens")
    op.drop_table("email_tokens")

    op.drop_index("ix_announcements_sent_at", table_name="announcements")
    op.drop_index("ix_announcements_scheduled_at", table_name="announcements")
    op.drop_table("announcements")

    op.drop_table("notification_templates")

    op.drop_index(
        "ix_notification_type_preferences_user_id", table_name="notification_type_preferences"
    )
    op.drop_table("notification_type_preferences")

    op.drop_index("ix_user_blocks_blocked_id", table_name="user_blocks")
    op.drop_index("ix_user_blocks_blocker_id", table_name="user_blocks")
    op.drop_table("user_blocks")

    op.drop_index("ix_message_reports_message_id", table_name="message_reports")
    op.drop_table("message_reports")

    op.drop_index("ix_message_attachments_message_id", table_name="message_attachments")
    op.drop_table("message_attachments")

    op.drop_index("ix_messages_created_at", table_name="messages")
    op.drop_index("ix_messages_sender_id", table_name="messages")
    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_conversation_participants_user_id", table_name="conversation_participants")
    op.drop_index(
        "ix_conversation_participants_conversation_id", table_name="conversation_participants"
    )
    op.drop_table("conversation_participants")

    op.drop_index("ix_conversations_status", table_name="conversations")
    op.drop_index("ix_conversations_delivery_id", table_name="conversations")
    op.drop_index("ix_conversations_order_id", table_name="conversations")
    op.drop_index("ix_conversations_type", table_name="conversations")
    op.drop_table("conversations")

    # --- drop new enum types ---------------------------------------------------
    postgresql.ENUM(name="email_token_purpose").drop(bind, checkfirst=True)
    postgresql.ENUM(name="announcement_target").drop(bind, checkfirst=True)
    postgresql.ENUM(name="language").drop(bind, checkfirst=True)
    postgresql.ENUM(name="notification_channel").drop(bind, checkfirst=True)
    postgresql.ENUM(name="notification_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="message_report_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="message_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="conversation_participant_role").drop(bind, checkfirst=True)
    postgresql.ENUM(name="conversation_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="conversation_type").drop(bind, checkfirst=True)

    # --- shrink notification_type back -----------------------------------------
    op.execute(
        "UPDATE notifications SET type = 'SYSTEM_ALERT' "
        "WHERE type::text IN ('SECURITY_ALERT', 'SYSTEM_ANNOUNCEMENT')"
    )
    old_notification_type = postgresql.ENUM(
        *NOTIFICATION_TYPE_VALUES_BEFORE, name="notification_type_old"
    )
    old_notification_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")
