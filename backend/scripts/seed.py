"""Development seed data — product categories and one approved test user per
role (farmer/buyer/driver/admin), each with the minimal profile needed to
exercise the API by hand, plus a SUPER_ADMIN admin-panel account (Phase 11)
linked to the seeded admin user, and the platform settings/feature flags
catalog. Idempotent: safe to run more than once.

No production secrets here — test users are recognisable by their +99890123456x
phone numbers and are only ever inserted, never used to grant real access
(auth/OTP is Phase 3); the seeded admin-panel password is equally a
recognisable dev-only placeholder (see SEED_ADMIN_EMAIL/PASSWORD below).

Run with:
    python -m scripts.seed
"""

from decimal import Decimal

from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.passwords import hash_password
from app.models import (
    Address,
    AdminRole,
    AdminUser,
    BuyerProfile,
    DriverProfile,
    Farm,
    FarmerProfile,
    Product,
    ProductCategory,
    User,
    Vehicle,
)
from app.models.enums import (
    AdminRoleName,
    BusinessType,
    ProductStatus,
    ProductUnit,
    UserRole,
    VehicleType,
    VerificationStatus,
)
from app.services.settings_service import SettingsService
from app.services.template_service import TemplateService

CATEGORY_SEED = [
    ("Sabzavotlar", "vegetables"),
    ("Mevalar", "fruits"),
    ("Don mahsulotlari", "grains"),
    ("Sut mahsulotlari", "dairy"),
    ("Go'sht", "meat"),
    ("Boshqa", "other"),
]

TEST_USERS = {
    "farmer": {"phone": "+998901234567", "full_name": "Test Fermer", "role": UserRole.FARMER},
    "buyer": {"phone": "+998901234568", "full_name": "Test Xaridor", "role": UserRole.BUYER},
    "driver": {"phone": "+998901234569", "full_name": "Test Haydovchi", "role": UserRole.DRIVER},
    "admin": {"phone": "+998901234570", "full_name": "Test Admin", "role": UserRole.ADMIN},
}

# Tashkent-area coordinate used for the sample farm/address.
SAMPLE_LAT, SAMPLE_LNG = Decimal("41.311081"), Decimal("69.240562")


def _point(lat: Decimal, lng: Decimal) -> WKTElement:
    return WKTElement(f"POINT({lng} {lat})", srid=4326)


def _get_or_create_user(db, key: str) -> User:
    data = TEST_USERS[key]
    user = db.scalars(select(User).where(User.phone == data["phone"])).first()
    if user:
        return user
    user = User(
        phone=data["phone"],
        full_name=data["full_name"],
        role=data["role"],
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    return user


def _seed_categories(db) -> dict[str, ProductCategory]:
    categories: dict[str, ProductCategory] = {}
    for name, slug in CATEGORY_SEED:
        category = db.scalars(select(ProductCategory).where(ProductCategory.slug == slug)).first()
        if not category:
            category = ProductCategory(name=name, slug=slug)
            db.add(category)
            db.flush()
        categories[slug] = category
    return categories


# Phase 11 — dev-only admin panel login, same spirit as the phone-based test
# users above (recognisable, never used to grant real access).
SEED_ADMIN_EMAIL = "admin@agrosotib.uz"
SEED_ADMIN_PASSWORD = "Admin12345!"


def _seed_admin_panel_account(db, admin_user: User) -> None:
    """Links the seeded `User(role=ADMIN)` to a SUPER_ADMIN `AdminUser`
    account so the new email+password admin panel login works out of the
    box for local development, on top of the legacy grandfather path
    (see core/dependencies.py::AdminPrincipal) that already lets this same
    `admin_user` use every `/admin/*` endpoint via the regular phone+OTP
    login."""
    super_admin_role = db.scalars(
        select(AdminRole).where(AdminRole.name == AdminRoleName.SUPER_ADMIN)
    ).first()
    if super_admin_role is None:
        # Migration hasn't seeded roles yet (e.g. a fresh DB pre-upgrade) —
        # nothing to link to, skip silently rather than fail the whole seed.
        return

    existing = db.scalars(select(AdminUser).where(AdminUser.user_id == admin_user.id)).first()
    if existing:
        return

    db.add(
        AdminUser(
            user_id=admin_user.id,
            email=SEED_ADMIN_EMAIL,
            password_hash=hash_password(SEED_ADMIN_PASSWORD),
            admin_role_id=super_admin_role.id,
        )
    )
    db.flush()


def seed() -> None:
    db = SessionLocal()
    try:
        categories = _seed_categories(db)

        farmer_user = _get_or_create_user(db, "farmer")
        buyer_user = _get_or_create_user(db, "buyer")
        driver_user = _get_or_create_user(db, "driver")
        admin_user = _get_or_create_user(db, "admin")
        _seed_admin_panel_account(db, admin_user)
        SettingsService(db).ensure_seeded()
        TemplateService(db).ensure_seeded()

        farmer_profile = db.scalars(
            select(FarmerProfile).where(FarmerProfile.user_id == farmer_user.id)
        ).first()
        if not farmer_profile:
            farmer_profile = FarmerProfile(
                user_id=farmer_user.id,
                business_name="Test Fermer Xo'jaligi",
                verification_status=VerificationStatus.APPROVED,
            )
            db.add(farmer_profile)
            db.flush()

        farm_address = db.scalars(select(Address).where(Address.user_id == farmer_user.id)).first()
        if not farm_address:
            farm_address = Address(
                user_id=farmer_user.id,
                title="Asosiy dala",
                address_line="Toshkent viloyati, Qibray tumani",
                city="Toshkent",
                latitude=SAMPLE_LAT,
                longitude=SAMPLE_LNG,
                location=_point(SAMPLE_LAT, SAMPLE_LNG),
            )
            db.add(farm_address)
            db.flush()

        farm = db.scalars(select(Farm).where(Farm.farmer_id == farmer_profile.id)).first()
        if not farm:
            farm = Farm(
                farmer_id=farmer_profile.id,
                name="Namuna dala",
                address_id=farm_address.id,
                area_hectare=Decimal("2.5"),
                location=_point(SAMPLE_LAT, SAMPLE_LNG),
            )
            db.add(farm)
            db.flush()

        buyer_profile = db.scalars(
            select(BuyerProfile).where(BuyerProfile.user_id == buyer_user.id)
        ).first()
        if not buyer_profile:
            buyer_profile = BuyerProfile(
                user_id=buyer_user.id,
                company_name="Test Restoran",
                business_type=BusinessType.RESTAURANT,
            )
            db.add(buyer_profile)
            db.flush()

        driver_profile = db.scalars(
            select(DriverProfile).where(DriverProfile.user_id == driver_user.id)
        ).first()
        if not driver_profile:
            driver_profile = DriverProfile(
                user_id=driver_user.id,
                license_number="AA1234567",
                verification_status=VerificationStatus.APPROVED,
            )
            db.add(driver_profile)
            db.flush()

        vehicle = db.scalars(select(Vehicle).where(Vehicle.driver_id == driver_profile.id)).first()
        if not vehicle:
            vehicle = Vehicle(
                driver_id=driver_profile.id,
                vehicle_type=VehicleType.VAN,
                brand="Damas",
                model="2020",
                plate_number="01A123AA",
                capacity_kg=Decimal("1000"),
                year=2020,
            )
            db.add(vehicle)
            db.flush()

        product_seed = [
            (
                "Pomidor",
                "vegetables",
                Decimal("8000"),
                ProductUnit.KG,
                Decimal("1000"),
                Decimal("50"),
            ),
            ("Olma", "fruits", Decimal("12000"), ProductUnit.KG, Decimal("500"), Decimal("20")),
        ]
        for name, category_slug, price, unit, qty, min_qty in product_seed:
            slug = name.lower()
            existing = db.scalars(select(Product).where(Product.slug == slug)).first()
            if existing:
                continue
            db.add(
                Product(
                    farmer_id=farmer_profile.id,
                    farm_id=farm.id,
                    category_id=categories[category_slug].id,
                    name=name,
                    slug=slug,
                    price=price,
                    unit=unit,
                    available_quantity=qty,
                    minimum_order_quantity=min_qty,
                    status=ProductStatus.ACTIVE,
                )
            )

        db.commit()
        print("Seed complete: categories, farmer/buyer/driver/admin, farm, vehicle, products.")
        print(f"Admin panel login: {SEED_ADMIN_EMAIL} / {SEED_ADMIN_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
