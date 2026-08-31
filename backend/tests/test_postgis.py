from geoalchemy2.elements import WKTElement
from geoalchemy2.functions import ST_Distance, ST_DWithin
from sqlalchemy import select

from app.models.address import Address

# Two points in Tashkent ~1.1km apart, and one in Samarkand (~260km away) —
# used to exercise ST_DWithin / ST_Distance the way the driver-matching
# nearby-search query will (docs/business-logic.md §3).
TASHKENT_A = (41.311081, 69.240562)
TASHKENT_B = (41.320000, 69.250000)
SAMARKAND = (39.627001, 66.975006)


def _address(db, lat: float, lng: float) -> Address:
    address = Address(
        address_line="Test",
        latitude=lat,
        longitude=lng,
        location=WKTElement(f"POINT({lng} {lat})", srid=4326),
    )
    db.add(address)
    db.flush()
    return address


def test_address_location_round_trips(db):
    address = _address(db, *TASHKENT_A)
    db.refresh(address)

    assert address.location is not None


def test_st_distance_between_known_points(db):
    a = _address(db, *TASHKENT_A)
    samarkand = _address(db, *SAMARKAND)

    distance_meters = db.scalar(select(ST_Distance(a.location, samarkand.location)))

    # geography distance is great-circle, in meters — Tashkent-Samarkand is
    # roughly 260km as the crow flies.
    assert 200_000 < distance_meters < 320_000


def test_st_dwithin_finds_nearby_and_excludes_far(db):
    origin = _address(db, *TASHKENT_A)
    nearby = _address(db, *TASHKENT_B)
    far = _address(db, *SAMARKAND)

    within_5km = list(
        db.scalars(
            select(Address).where(
                Address.id != origin.id,
                ST_DWithin(Address.location, origin.location, 5_000),
            )
        )
    )

    assert nearby.id in {a.id for a in within_5km}
    assert far.id not in {a.id for a in within_5km}
