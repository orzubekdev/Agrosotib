"""Product slug generation (Phase 6 spec §13). ASCII-only, lowercase,
hyphen-separated — apostrophes (o'zbek-style names) are dropped rather than
turned into a hyphen so "Bo'z" doesn't become the noisy "bo--z"."""

import re
from collections.abc import Callable

_APOSTROPHES = re.compile(r"['’ʻ`]")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    text = _APOSTROPHES.sub("", text.lower())
    text = _NON_ALNUM.sub("-", text).strip("-")
    return text or "product"


def unique_slug(base_name: str, *, slug_exists: Callable[[str], bool]) -> str:
    """Appends -2, -3, ... until `slug_exists(candidate)` returns False."""
    base = slugify(base_name)
    if not slug_exists(base):
        return base
    suffix = 2
    while slug_exists(f"{base}-{suffix}"):
        suffix += 1
    return f"{base}-{suffix}"
