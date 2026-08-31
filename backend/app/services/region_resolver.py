"""Best-effort text-match region resolution (spec §26, `docs/database.md`
§18) — not real geocoding. `Region.aliases` is a lowercased, comma-separated
list of city/district spellings; an address resolves to the first region
whose name or alias appears as a substring of its (lowercased) `city` or
`district`. No match -> `region_id` stays NULL on the address itself (the
"unresolved" fact is preserved), while aggregation queries fall back to the
seeded UNK sentinel row so region-grouped reports never have to special-case
NULL."""

from sqlalchemy.orm import Session

from app.models.region import Region
from app.repositories.region_repository import RegionRepository


class RegionResolver:
    def __init__(self, db: Session):
        self.db = db
        self.regions = RegionRepository(db)

    def resolve(self, *, city: str | None, district: str | None) -> Region | None:
        haystack = f"{city or ''} {district or ''}".strip().lower()
        if not haystack:
            return None
        for region in self.regions.list_active():
            if region.code == "UNK":
                continue
            aliases = [a.strip() for a in (region.aliases or "").split(",")]
            candidates = [region.name.lower(), *aliases]
            if any(candidate and candidate in haystack for candidate in candidates):
                return region
        return None
