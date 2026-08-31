"""Cyrillic <-> Latin Uzbek transliteration (spec §21: "Tomato/tomato/
TOMATO/Pomidor/помидор kabi variantlarni... qo'llab-quvvatlash"). Pure,
deterministic, no external service — a Postgres `tsvector('simple', ...)`
tokenizes a stored Cyrillic name and a Latin query into disjoint tokens
that can never match each other on their own, so the search layer tries
the query both as typed and cross-transliterated (see `product_repository.
py::search`'s `q_variants`).

Both directions use the official Uzbek Cyrillic/Latin correspondence
table. Latin -> Cyrillic is a greedy longest-match tokenizer (digraphs
like "sh"/"ch"/"yo" must be checked before their single-letter prefixes)
since several Latin letter pairs map to one Cyrillic letter.
"""

import re

# Ordered longest-first for the greedy Latin -> Cyrillic matcher below.
_LATIN_TO_CYRILLIC_PAIRS: list[tuple[str, str]] = [
    ("yo", "ё"),
    ("yu", "ю"),
    ("ya", "я"),
    ("sh", "ш"),
    ("ch", "ч"),
    ("oʻ", "ў"),
    ("o'", "ў"),
    ("gʻ", "ғ"),
    ("g'", "ғ"),
    ("ng", "нг"),
    ("a", "а"),
    ("b", "б"),
    ("d", "д"),
    ("e", "е"),
    ("f", "ф"),
    ("g", "г"),
    ("h", "ҳ"),
    ("i", "и"),
    ("j", "ж"),
    ("k", "к"),
    ("l", "л"),
    ("m", "м"),
    ("n", "н"),
    ("o", "о"),
    ("p", "п"),
    ("q", "қ"),
    ("r", "р"),
    ("s", "с"),
    ("t", "т"),
    ("u", "у"),
    ("v", "в"),
    ("x", "х"),
    ("y", "й"),
    ("z", "з"),
]

_CYRILLIC_TO_LATIN: dict[str, str] = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "yo",
    "ж": "j",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "x",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "sh",
    "ъ": "",
    "ы": "i",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
    "ў": "oʻ",
    "қ": "q",
    "ғ": "gʻ",
    "ҳ": "h",
}

_HAS_CYRILLIC = re.compile(r"[а-яёўқғҳ]", re.IGNORECASE)


def is_cyrillic(text: str) -> bool:
    return bool(_HAS_CYRILLIC.search(text))


def cyrillic_to_latin(text: str) -> str:
    return "".join(_CYRILLIC_TO_LATIN.get(ch.lower(), ch) for ch in text)


def latin_to_cyrillic(text: str) -> str:
    result: list[str] = []
    lowered = text.lower()
    i = 0
    while i < len(lowered):
        for latin, cyrillic in _LATIN_TO_CYRILLIC_PAIRS:
            if lowered.startswith(latin, i):
                result.append(cyrillic)
                i += len(latin)
                break
        else:
            result.append(lowered[i])
            i += 1
    return "".join(result)


def transliterated_variant(text: str) -> str | None:
    """Returns the cross-script version of `text` if it contains at least
    one Cyrillic letter (-> Latin) or looks Latin (-> Cyrillic), or None if
    transliteration wouldn't change anything meaningful (e.g. pure digits).
    The caller ORs both the original and this variant into the search."""
    if not text.strip():
        return None
    variant = cyrillic_to_latin(text) if is_cyrillic(text) else latin_to_cyrillic(text)
    return variant if variant != text else None
