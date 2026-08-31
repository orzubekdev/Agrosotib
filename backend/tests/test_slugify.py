"""Pure function, no I/O — Phase 6 spec §13."""

from app.utils.slugify import slugify, unique_slug


def test_basic_slugify():
    assert slugify("Yangi Samarqand Pomidori") == "yangi-samarqand-pomidori"


def test_slugify_strips_apostrophes_not_hyphenates_them():
    assert slugify("Bo'z bug'doy") == "boz-bugdoy"


def test_slugify_collapses_repeated_separators():
    assert slugify("Pomidor   --  yangi!!") == "pomidor-yangi"


def test_slugify_empty_falls_back():
    assert slugify("!!!") == "product"


def test_unique_slug_returns_base_when_free():
    assert unique_slug("Pomidor", slug_exists=lambda s: False) == "pomidor"


def test_unique_slug_appends_suffix_on_collision():
    taken = {"pomidor", "pomidor-2"}
    assert unique_slug("Pomidor", slug_exists=lambda s: s in taken) == "pomidor-3"
