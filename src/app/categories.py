"""Match spoken words to FamilyWall categories, lists and suggestions.

Pure text functions, no network: the FamilyWall client feeds them the
categories, lists and suggestions it downloads.

Matching works on "stems": lowercase, no accents, no punctuation or emoji,
filler words dropped, and each word cut before its final vowels (after a
final "s"). So "apples" and "Apple" compare equal, as do Italian plurals and
singulars such as "Mozzarelle" and "mozzarella".
"""

import difflib
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache

# Filler words that carry no meaning in category or item names: "and", "of"... as in
# "Fruits and Vegetables", and their Italian counterparts "e", "di"... as in
# "Carne & Pesce" (meat and fish) or "Festa di compleanno" (birthday party).
_FILLERS = frozenset(
    {
        "e",
        "ed",
        "di",
        "da",
        "del",
        "della",
        "dei",
        "delle",
        "per",
        "con",
        "and",
        "of",
        "the",
        "for",
        "with",
    }
)
_WORDS = re.compile(r"[a-z0-9]+")
_MIN_LEN = 3  # shorter words only count in an exact match: tea ("te") is not part of DIY ("Fai da te")
# Shorter stems are never fuzzy-matched: "pastries" is not "pasta", dog ("cane") is not meat ("carne").
_FUZZY_LEN = 5
_FUZZY = 0.85  # similarity needed to accept a misheard word ("beverges", "formagi")


@dataclass(frozen=True)
class Category:
    id: str  # FamilyWall metaId, e.g. "taskCategory/123_403"
    name: str  # as shown in the app, e.g. "Dairy & Eggs", "Latte & Formaggi"
    synonyms: tuple[str, ...] = ()  # other names, for built-in categories ("dairy", "latticini")


@lru_cache(maxsize=4096)  # the same names come back several times in a request
def normalize(text: str) -> str:
    """Lowercase, without accents, punctuation or emoji, single spaces."""
    plain = text.lower()
    if not plain.isascii():
        decomposed = unicodedata.normalize("NFKD", plain)
        plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(_WORDS.findall(plain))


def stem(word: str) -> str:
    """Cut a plural "s", then the final vowels: "apples" -> "appl", "mozzarelle" -> "mozzarell"."""
    base = word[:-1] if len(word) > _MIN_LEN and word.endswith("s") else word
    cut = base.rstrip("aeiou")
    return cut if len(cut) >= _MIN_LEN else base


def stems(text: str) -> list[str]:
    """The meaningful words of a text, stemmed."""
    return [stem(w) for w in normalize(text).split() if w not in _FILLERS]


@lru_cache(maxsize=4096)
def key(text: str) -> str:
    """Comparison key of an item name: "Apples" and "apple" share it, as do "Mozzarelle"
    and "mozzarella"."""
    return " ".join(stems(text))


def might_match(names: list[str]) -> Callable[[str], bool]:
    """A quick test for the texts lookup() could match with one of `names`.

    It rules out most of the others without normalizing them, which takes much
    longer. A match has the same words, up to plurals: it contains the first stem.
    """
    first = [(stems(name) or normalize(name).split() or [""])[0] for name in names]
    return lambda text: not text.isascii() or any(stem in text.lower() for stem in first)


def build_index(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Index (name, value) pairs for lookup(): by exact name, and by key when
    the key is unambiguous: fish ("Pesce") and peach ("Pesca") share a key but not an
    aisle."""
    index: dict[str, str] = {}
    by_key: dict[str, set[str]] = {}
    for name, value in pairs:
        index.setdefault("=" + normalize(name), value)
        by_key.setdefault(key(name), set()).add(value)
    for k, values in by_key.items():
        if k and len(values) == 1:
            index.setdefault(k, next(iter(values)))
    return index


def lookup(index: dict[str, str], text: str) -> str | None:
    """The value for an item name: same name first, then same key."""
    return index.get("=" + normalize(text)) or index.get(key(text))


def best_match(spoken: str, categories: list[Category]) -> Category | None:
    """The category the user meant, or None if none is close enough.

    Category names are tried first, then synonyms, each with the same rules
    in order: the same name; the same words up to plurals; a name that
    contains every word said ("surgelati" -> "Piatti pronti & Surgelati"),
    preferring the shortest; a name whose words sound almost the same
    ("formagi" -> "Latte & Formaggi").
    """
    found = matches(spoken, [(c.name, c) for c in categories]) or matches(
        spoken, [(s, c) for c in categories for s in c.synonyms]
    )
    return found[0] if found else None


def matches[T](spoken: str, labels: list[tuple[str, T]]) -> list[T]:
    """What the first of best_match()'s rules to find something finds, the best one first."""
    said = normalize(spoken)
    said_stems = stems(spoken)
    if not said:
        return []

    same_name = [value for label, value in labels if normalize(label) == said]
    if same_name:
        return same_name
    same_words = [value for label, value in labels if stems(label) == said_stems]
    if same_words:
        return same_words

    meaningful = [s for s in said_stems if len(s) >= _MIN_LEN]
    if not meaningful:
        return []

    containing = [
        (len(stems(label)), value) for label, value in labels if set(meaningful) <= set(stems(label))
    ]
    if containing:
        return [value for _, value in sorted(containing, key=lambda pair: pair[0])]

    if any(len(s) < _FUZZY_LEN for s in meaningful):
        return []
    similar: list[tuple[float, T]] = []
    for label, value in labels:
        words = [w for w in stems(label) if len(w) >= _FUZZY_LEN]
        if not words:
            continue
        # Every word said must sound like some word of the label.
        score = min(max(difflib.SequenceMatcher(None, s, w).ratio() for w in words) for s in meaningful)
        if score >= _FUZZY:
            similar.append((score, value))
    return [value for _, value in sorted(similar, key=lambda pair: -pair[0])]
