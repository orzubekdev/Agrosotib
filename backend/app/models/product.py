import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import (
    ProductModerationStatus,
    ProductRejectionReason,
    ProductStatus,
    ProductUnit,
    QualityGrade,
)


class ProductCategory(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "product_categories"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Phase 11 spec §18 — admin category CRUD, nested-ready. NULL = top-level.
    # SET NULL on delete rather than CASCADE: deleting a parent category
    # should not silently delete its children (admin re-parents them first).
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_categories.id", ondelete="SET NULL"), index=True
    )
    image_url: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    products: Mapped[list["Product"]] = relationship(back_populates="category")
    parent: Mapped["ProductCategory | None"] = relationship(remote_side="ProductCategory.id")


class Product(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("available_quantity >= 0", name="available_quantity_non_negative"),
        CheckConstraint("minimum_order_quantity > 0", name="minimum_order_quantity_positive"),
        Index("ix_products_price", "price"),
        Index("ix_products_created_at", "created_at"),
        Index("ix_products_harvest_date", "harvest_date"),
        Index("ix_products_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_products_sku", "sku", unique=True),
    )

    # farmer_id is the legacy, still-live ownership column (read by ~50
    # existing call sites) — see docs/PHASE_23_FARMER_TO_SELLER.md. seller_id
    # is the new column, kept in sync at write time (product_service.create);
    # both always hold the same value for every row.
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farms.id", ondelete="SET NULL")
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(280), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    unit: Mapped[ProductUnit] = mapped_column(
        Enum(ProductUnit, name="product_unit"), nullable=False
    )
    available_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    minimum_order_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    harvest_date: Mapped[date | None] = mapped_column(Date)
    # Phase 17 spec §56 — only meaningful for perishables; NULL means "not
    # applicable," not "unknown."
    expiry_date: Mapped[date | None] = mapped_column(Date)
    quality_grade: Mapped[QualityGrade | None] = mapped_column(
        Enum(QualityGrade, name="quality_grade")
    )
    # Phase 17 spec §24 — a free-text override, defaulted from the farm's
    # own address at creation time but editable independently (a farmer
    # near a region border may want to advertise a differently-named
    # growing area than their registered farm address).
    origin_region: Mapped[str | None] = mapped_column(String(100))
    # Phase 24 — generic, category-agnostic specifications (brand/model/RAM
    # for electronics, material/size/color for clothing, grade/weight for
    # construction materials, ...). Free-form key/value, validated only as
    # "must be a JSON object" at the schema layer (schemas/product.py) — no
    # per-category schema/attribute-definition engine, deliberately (see
    # docs/PHASE_24_UNIVERSAL_PRODUCT_ATTRIBUTES.md). NULL for every
    # pre-Phase-24 product; harvest_date/quality_grade/origin_region above
    # stay as their own typed columns rather than moving into here — this
    # is additive, not a replacement.
    attributes: Mapped[dict | None] = mapped_column(JSONB)
    # Backend-generated, never client-supplied (spec §67) — see
    # `app/services/sku_service.py`. Nullable only because it's backfilled
    # lazily for any pre-Phase-17 row rather than requiring a data
    # migration; every new product always gets one at creation time.
    sku: Mapped[str | None] = mapped_column(String(40))
    delivery_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pickup_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[ProductStatus] = mapped_column(
        Enum(ProductStatus, name="product_status"),
        nullable=False,
        default=ProductStatus.DRAFT,
        index=True,
    )
    # Phase 11 spec §16-17 — admin content moderation, independent of the
    # farmer-controlled `status` above. Defaults to APPROVED (server_default
    # too, in the migration) so every Phase 6-10 product stays visible
    # exactly as before until an admin actively moderates one.
    moderation_status: Mapped[ProductModerationStatus] = mapped_column(
        Enum(ProductModerationStatus, name="product_moderation_status"),
        nullable=False,
        default=ProductModerationStatus.APPROVED,
        index=True,
    )
    rejection_reason: Mapped[ProductRejectionReason | None] = mapped_column(
        Enum(ProductRejectionReason, name="product_rejection_reason")
    )
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Denormalized product-review aggregate (Phase 12 spec §14-15, §63) —
    # recomputed by ProductReviewService on every review write, so the
    # marketplace list/detail views never need a per-row aggregate join.
    average_rating: Mapped[float | None] = mapped_column(Numeric(3, 2))
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Postgres-generated column (STORED) — kept in sync automatically on every
    # INSERT/UPDATE, no application code has to remember to update it.
    # 'simple' config = no stemming/stopwords, so it's IMMUTABLE (required for
    # a generated column) and doesn't assume a language. Category-name search
    # is handled separately as a join+ILIKE (ProductSearchService).
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(description, ''))",
            persisted=True,
        ),
    )

    # foreign_keys pinned to farmer_id: seller_id is a second FK to the same
    # table (kept in sync, not yet relationship-mapped — see farmer_id's
    # comment above), which would otherwise make this join ambiguous.
    farmer: Mapped["SellerProfile"] = relationship(
        back_populates="products", foreign_keys=[farmer_id]
    )
    farm: Mapped["Farm | None"] = relationship(back_populates="products")
    category: Mapped["ProductCategory"] = relationship(back_populates="products")
    images: Mapped[list["ProductImage"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProductImage.sort_order",
    )
    price_tiers: Mapped[list["ProductPriceTier"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProductPriceTier.min_quantity",
    )


class ProductImage(UUIDMixin, Base):
    __tablename__ = "product_images"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Phase 17 spec §13 — exactly one image per product should be
    # is_primary=True; enforced app-side (ProductImageService), not by a
    # DB constraint, since a partial-unique-per-product-id index adds
    # complexity for a rule that's simple to keep correct at the one
    # write path that sets it.
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["Product"] = relationship(back_populates="images")
