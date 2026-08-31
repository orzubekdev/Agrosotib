"""initial_schema

Revision ID: a1c2e3f4b5d6
Revises:
Create Date: 2026-08-27 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "a1c2e3f4b5d6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


ENUM_DEFS: dict[str, list[str]] = {
    "user_role": ["FARMER", "BUYER", "DRIVER", "ADMIN"],
    "verification_status": ["PENDING", "APPROVED", "REJECTED"],
    "business_type": ["RESTAURANT", "SHOP", "SUPERMARKET", "CAFE", "OTHER"],
    "driver_status": ["OFFLINE", "AVAILABLE", "BUSY", "ON_DELIVERY"],
    "vehicle_type": ["CAR", "MINIVAN", "VAN", "TRUCK", "REFRIGERATED_TRUCK", "OTHER"],
    "vehicle_document_type": ["TECH_PASSPORT", "INSURANCE", "OTHER"],
    "document_status": ["PENDING", "APPROVED", "REJECTED", "EXPIRED"],
    "product_unit": ["KG", "TON", "LITER", "PIECE", "BOX"],
    "product_status": ["DRAFT", "ACTIVE", "OUT_OF_STOCK", "INACTIVE"],
    "delivery_method": ["PICKUP", "FARMER_DELIVERY", "AGROSOTIB_DRIVER"],
    "order_status": [
        "PENDING",
        "CONFIRMED",
        "FARMER_ACCEPTED",
        "DRIVER_SEARCHING",
        "DRIVER_ASSIGNED",
        "DRIVER_ARRIVED",
        "PICKED_UP",
        "IN_TRANSIT",
        "DELIVERED",
        "CANCELLED",
        "COMPLETED",
    ],
    "delivery_request_status": [
        "SEARCHING",
        "ASSIGNED",
        "DRIVER_ARRIVED",
        "PICKED_UP",
        "IN_TRANSIT",
        "DELIVERED",
        "CANCELLED",
    ],
    "driver_offer_status": ["SENT", "ACCEPTED", "REJECTED", "EXPIRED"],
    "rejection_reason": ["LOW_PRICE", "TOO_FAR", "HEAVY_CARGO", "BUSY", "WRONG_ROUTE", "OTHER"],
    "payment_status": ["PENDING", "PROCESSING", "PAID", "FAILED", "REFUNDED"],
    "payment_provider": ["MOCK", "OTHER"],
    "transaction_type": [
        "BUYER_PAYMENT",
        "FARMER_PAYOUT",
        "DRIVER_PAYOUT",
        "PLATFORM_COMMISSION",
        "REFUND",
    ],
    "notification_type": [
        "ORDER_CREATED",
        "ORDER_CONFIRMED",
        "FARMER_ACCEPTED",
        "DRIVER_SEARCHING",
        "DRIVER_ASSIGNED",
        "DRIVER_ARRIVED",
        "ORDER_PICKED_UP",
        "ORDER_IN_TRANSIT",
        "ORDER_DELIVERED",
        "PAYMENT_COMPLETED",
        "NEW_DRIVER_JOB",
    ],
    "complaint_status": ["OPEN", "IN_REVIEW", "RESOLVED", "REJECTED"],
}


def _enum(name: str) -> postgresql.ENUM:
    """Reference an already-created Postgres ENUM type (create_type=False —
    the type itself is created once up front in `upgrade()`)."""
    return postgresql.ENUM(*ENUM_DEFS[name], name=name, create_type=False)


def upgrade() -> None:
    bind = op.get_bind()

    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    for name, values in ENUM_DEFS.items():
        postgresql.ENUM(*values, name=name).create(bind, checkfirst=True)

    # --- users ---------------------------------------------------------
    op.create_table(
        "users",
        _uuid_pk(),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("full_name", sa.String(255)),
        sa.Column("role", _enum("user_role"), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("is_verified", sa.Boolean, nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
    )
    op.create_index("ix_users_phone", "users", ["phone"])
    op.create_index("ix_users_role", "users", ["role"])

    # --- addresses -------------------------------------------------------
    op.create_table(
        "addresses",
        _uuid_pk(),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")
        ),
        sa.Column("title", sa.String(100)),
        sa.Column("address_line", sa.Text, nullable=False),
        sa.Column("city", sa.String(100)),
        sa.Column("district", sa.String(100)),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_addresses_location", "addresses", ["location"], postgresql_using="gist")

    # --- farmer_profiles -------------------------------------------------
    op.create_table(
        "farmer_profiles",
        _uuid_pk(),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("business_name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("rating", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("total_sales", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column(
            "verification_status",
            _enum("verification_status"),
            nullable=False,
            server_default="PENDING",
        ),
        *_timestamps(),
        sa.UniqueConstraint("user_id", name="uq_farmer_profiles_user_id"),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
    )

    # --- buyer_profiles ----------------------------------------------------
    op.create_table(
        "buyer_profiles",
        _uuid_pk(),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("business_type", _enum("business_type"), nullable=False),
        sa.Column("tax_id", sa.String(50)),
        sa.Column("description", sa.Text),
        sa.Column("rating", sa.Numeric(3, 2), nullable=False, server_default="0"),
        *_timestamps(),
        sa.UniqueConstraint("user_id", name="uq_buyer_profiles_user_id"),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
    )

    # --- driver_profiles -----------------------------------------------
    op.create_table(
        "driver_profiles",
        _uuid_pk(),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("license_number", sa.String(50)),
        sa.Column(
            "verification_status",
            _enum("verification_status"),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("status", _enum("driver_status"), nullable=False, server_default="OFFLINE"),
        sa.Column("rating", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("total_deliveries", sa.Integer, nullable=False, server_default="0"),
        sa.Column("acceptance_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("current_location", Geography(geometry_type="POINT", srid=4326)),
        sa.Column("current_location_updated_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.UniqueConstraint("user_id", name="uq_driver_profiles_user_id"),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="rating_range"),
        sa.CheckConstraint(
            "acceptance_rate >= 0 AND acceptance_rate <= 100", name="acceptance_rate_range"
        ),
    )
    op.create_index("ix_driver_profiles_status", "driver_profiles", ["status"])
    op.create_index(
        "ix_driver_profiles_current_location",
        "driver_profiles",
        ["current_location"],
        postgresql_using="gist",
    )

    # --- farms -----------------------------------------------------------
    op.create_table(
        "farms",
        _uuid_pk(),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column(
            "address_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("addresses.id", ondelete="SET NULL"),
        ),
        sa.Column("area_hectare", sa.Numeric(10, 2)),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326)),
        *_timestamps(),
    )
    op.create_index("ix_farms_location", "farms", ["location"], postgresql_using="gist")

    # --- vehicles ----------------------------------------------------------
    op.create_table(
        "vehicles",
        _uuid_pk(),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("vehicle_type", _enum("vehicle_type"), nullable=False),
        sa.Column("brand", sa.String(100)),
        sa.Column("model", sa.String(100)),
        sa.Column("plate_number", sa.String(20), nullable=False),
        sa.Column("capacity_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("year", sa.Integer),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.UniqueConstraint("plate_number", name="uq_vehicles_plate_number"),
        sa.CheckConstraint("capacity_kg > 0", name="capacity_kg_positive"),
    )

    # --- vehicle_documents ---------------------------------------------
    op.create_table(
        "vehicle_documents",
        _uuid_pk(),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_type", _enum("vehicle_document_type"), nullable=False),
        sa.Column("document_number", sa.String(100)),
        sa.Column("file_url", sa.Text, nullable=False),
        sa.Column("status", _enum("document_status"), nullable=False, server_default="PENDING"),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        *_timestamps(),
    )

    # --- driver_locations ------------------------------------------------
    op.create_table(
        "driver_locations",
        _uuid_pk(),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326), nullable=False),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("speed", sa.Numeric(6, 2)),
        sa.Column("heading", sa.Numeric(5, 2)),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_driver_locations_location", "driver_locations", ["location"], postgresql_using="gist"
    )
    op.create_index("ix_driver_locations_recorded_at", "driver_locations", ["recorded_at"])

    # --- product_categories ----------------------------------------------
    op.create_table(
        "product_categories",
        _uuid_pk(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.UniqueConstraint("slug", name="uq_product_categories_slug"),
    )

    # --- products ----------------------------------------------------------
    op.create_table(
        "products",
        _uuid_pk(),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "farm_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("farms.id", ondelete="SET NULL")
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(280), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("unit", _enum("product_unit"), nullable=False),
        sa.Column("available_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("minimum_order_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("harvest_date", sa.Date),
        sa.Column("delivery_available", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("pickup_available", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("status", _enum("product_status"), nullable=False, server_default="DRAFT"),
        *_timestamps(),
        sa.UniqueConstraint("slug", name="uq_products_slug"),
        sa.CheckConstraint("price > 0", name="price_positive"),
        sa.CheckConstraint("available_quantity >= 0", name="available_quantity_non_negative"),
        sa.CheckConstraint("minimum_order_quantity > 0", name="minimum_order_quantity_positive"),
    )
    op.create_index("ix_products_farmer_id", "products", ["farmer_id"])
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_index("ix_products_status", "products", ["status"])

    # --- product_images ------------------------------------------------
    op.create_table(
        "product_images",
        _uuid_pk(),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("image_url", sa.Text, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # --- carts / cart_items ------------------------------------------------
    op.create_table(
        "carts",
        _uuid_pk(),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        *_timestamps(),
        sa.UniqueConstraint("buyer_id", name="uq_carts_buyer_id"),
    )
    op.create_table(
        "cart_items",
        _uuid_pk(),
        sa.Column(
            "cart_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("carts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("price_snapshot", sa.Numeric(12, 2), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    # --- orders --------------------------------------------------------
    op.create_table(
        "orders",
        _uuid_pk(),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "pickup_address_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("addresses.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "delivery_address_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("addresses.id", ondelete="SET NULL"),
        ),
        sa.Column("order_number", sa.String(30), nullable=False),
        sa.Column("delivery_method", _enum("delivery_method"), nullable=False),
        sa.Column("status", _enum("order_status"), nullable=False, server_default="PENDING"),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("platform_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("notes", sa.Text),
        *_timestamps(),
        sa.UniqueConstraint("order_number", name="uq_orders_order_number"),
        sa.CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
        sa.CheckConstraint("delivery_fee >= 0", name="delivery_fee_non_negative"),
        sa.CheckConstraint("platform_fee >= 0", name="platform_fee_non_negative"),
        sa.CheckConstraint("total_amount >= 0", name="total_amount_non_negative"),
    )
    op.create_index("ix_orders_buyer_id", "orders", ["buyer_id"])
    op.create_index("ix_orders_farmer_id", "orders", ["farmer_id"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_created_at", "orders", ["created_at"])

    # --- order_items -----------------------------------------------------
    op.create_table(
        "order_items",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
        ),
        sa.Column("product_name_snapshot", sa.String(255), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("unit", _enum("product_unit"), nullable=False),
        sa.Column("total_price", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("unit_price > 0", name="unit_price_positive"),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint("total_price >= 0", name="total_price_non_negative"),
    )

    # --- order_status_history ---------------------------------------------
    op.create_table(
        "order_status_history",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("old_status", _enum("order_status")),
        sa.Column("new_status", _enum("order_status"), nullable=False),
        sa.Column(
            "changed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column("note", sa.Text),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # --- delivery_requests -----------------------------------------------
    op.create_table(
        "delivery_requests",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("pickup_location", Geography(geometry_type="POINT", srid=4326), nullable=False),
        sa.Column(
            "destination_location", Geography(geometry_type="POINT", srid=4326), nullable=False
        ),
        sa.Column("cargo_weight_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("cargo_volume", sa.Numeric(10, 2)),
        sa.Column("vehicle_type_required", _enum("vehicle_type")),
        sa.Column("distance_km", sa.Numeric(8, 2)),
        sa.Column("base_price", sa.Numeric(12, 2)),
        sa.Column("distance_price", sa.Numeric(12, 2)),
        sa.Column("weight_price", sa.Numeric(12, 2)),
        sa.Column("vehicle_fee", sa.Numeric(12, 2)),
        sa.Column("urgency_fee", sa.Numeric(12, 2)),
        sa.Column("total_price", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status", _enum("delivery_request_status"), nullable=False, server_default="SEARCHING"
        ),
        *_timestamps(),
        sa.UniqueConstraint("order_id", name="uq_delivery_requests_order_id"),
        sa.CheckConstraint("cargo_weight_kg > 0", name="cargo_weight_kg_positive"),
    )
    op.create_index("ix_delivery_requests_status", "delivery_requests", ["status"])
    op.create_index(
        "ix_delivery_requests_pickup_location",
        "delivery_requests",
        ["pickup_location"],
        postgresql_using="gist",
    )
    op.create_index(
        "ix_delivery_requests_destination_location",
        "delivery_requests",
        ["destination_location"],
        postgresql_using="gist",
    )

    # --- driver_offers -----------------------------------------------------
    op.create_table(
        "driver_offers",
        _uuid_pk(),
        sa.Column(
            "delivery_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("offered_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("distance_to_pickup_km", sa.Numeric(8, 2)),
        sa.Column("status", _enum("driver_offer_status"), nullable=False, server_default="SENT"),
        sa.Column("rejection_reason", _enum("rejection_reason")),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_driver_offers_delivery_request_id", "driver_offers", ["delivery_request_id"]
    )
    op.create_index("ix_driver_offers_driver_id", "driver_offers", ["driver_id"])
    op.create_index("ix_driver_offers_status", "driver_offers", ["status"])

    # --- driver_assignments ------------------------------------------------
    op.create_table(
        "driver_assignments",
        _uuid_pk(),
        sa.Column(
            "delivery_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.UniqueConstraint("delivery_request_id", name="uq_driver_assignments_delivery_request"),
    )
    op.create_index("ix_driver_assignments_driver_id", "driver_assignments", ["driver_id"])

    # --- payments / transactions --------------------------------------
    op.create_table(
        "payments",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("provider", _enum("payment_provider"), nullable=False, server_default="MOCK"),
        sa.Column("provider_transaction_id", sa.String(255)),
        sa.Column("status", _enum("payment_status"), nullable=False, server_default="PENDING"),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.CheckConstraint("amount > 0", name="amount_positive"),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"])

    op.create_table(
        "transactions",
        _uuid_pk(),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("type", _enum("transaction_type"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("description", sa.Text),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_transactions_order_id", "transactions", ["order_id"])

    # --- ratings -------------------------------------------------------
    op.create_table(
        "ratings",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "from_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "to_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("rating", sa.Integer, nullable=False),
        sa.Column("review", sa.Text),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "order_id", "from_user_id", "to_user_id", name="uq_ratings_order_from_to"
        ),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="rating_range"),
    )
    op.create_index("ix_ratings_order_id", "ratings", ["order_id"])

    # --- notifications ---------------------------------------------------
    op.create_table(
        "notifications",
        _uuid_pk(),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", _enum("notification_type"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("data", postgresql.JSONB),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])

    # --- favorites -------------------------------------------------------
    op.create_table(
        "favorites",
        _uuid_pk(),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "(product_id IS NOT NULL AND farmer_id IS NULL) OR (product_id IS NULL AND farmer_id IS NOT NULL)",
            name="exactly_one_target",
        ),
    )
    op.create_index(
        "uq_favorites_buyer_product",
        "favorites",
        ["buyer_id", "product_id"],
        unique=True,
        postgresql_where=sa.text("product_id IS NOT NULL"),
    )
    op.create_index(
        "uq_favorites_buyer_farmer",
        "favorites",
        ["buyer_id", "farmer_id"],
        unique=True,
        postgresql_where=sa.text("farmer_id IS NOT NULL"),
    )

    # --- complaints ------------------------------------------------------
    op.create_table(
        "complaints",
        _uuid_pk(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "against_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column("reason", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("status", _enum("complaint_status"), nullable=False, server_default="OPEN"),
        sa.Column("admin_note", sa.Text),
        *_timestamps(),
    )
    op.create_index("ix_complaints_order_id", "complaints", ["order_id"])
    op.create_index("ix_complaints_status", "complaints", ["status"])

    # --- admin_actions ---------------------------------------------------
    op.create_table(
        "admin_actions",
        _uuid_pk(),
        sa.Column(
            "admin_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True)),
        sa.Column("description", sa.Text),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_admin_actions_admin_user_id", "admin_actions", ["admin_user_id"])


def downgrade() -> None:
    bind = op.get_bind()

    for table in (
        "admin_actions",
        "complaints",
        "favorites",
        "notifications",
        "ratings",
        "transactions",
        "payments",
        "driver_assignments",
        "driver_offers",
        "delivery_requests",
        "order_status_history",
        "order_items",
        "orders",
        "cart_items",
        "carts",
        "product_images",
        "products",
        "product_categories",
        "driver_locations",
        "vehicle_documents",
        "vehicles",
        "farms",
        "driver_profiles",
        "buyer_profiles",
        "farmer_profiles",
        "addresses",
        "users",
    ):
        op.drop_table(table)

    for name in ENUM_DEFS:
        postgresql.ENUM(name=name).drop(bind, checkfirst=True)

    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
    op.execute("DROP EXTENSION IF EXISTS postgis")
