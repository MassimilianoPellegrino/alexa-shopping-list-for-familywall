"""Turn what the user said (Italian) into items, and items back into a sentence."""

import re

from familywall_alexa.config import env

# Strips a trailing "alla lista della spesa", "nella mia lista", "in spesa"...
# Also when it is all that was said, so it never becomes an item itself.
_TRAILING = re.compile(
    r"(?:^|\s+)(?:alla|nella|sulla|in)\s+(?:mia\s+)?(?:lista(?:\s+della\s+spesa)?|spesa)\s*$",
    re.IGNORECASE,
)

# "... nella categoria latticini", "... in categoria casa", "... sotto la categoria frutta"
_CATEGORY = re.compile(
    r"(?:^|\s+)(?:nella|alla|nel|in|sotto(?:\s+la)?|per\s+la)\s+categoria(?:\s+(?P<name>.*?))?\s*$",
    re.IGNORECASE,
)


def _strip_list(text: str) -> str:
    return _TRAILING.sub("", text.strip()).strip()


def _capitalize(text: str) -> str:
    return text[0].upper() + text[1:] if text else text


def parse_request(raw: str | None) -> tuple[list[str], str | None]:
    """Split "latte e burro nella categoria latticini" into the items and the category.

    The category is None when the user named none.
    """
    text = _strip_list(raw or "")
    category: str | None = None
    match = _CATEGORY.search(text)
    if match:
        category = _capitalize(_strip_list(match.group("name") or "").strip(" .")) or None
        text = _strip_list(text[:match.start()])
    return parse_items(text), category


def parse_items(raw: str | None) -> list[str]:
    """Split "latte, pane e uova" into ["Latte", "Pane", "Uova"] (deduplicated).

    FW_SPLIT_AND=false splits on commas only, for items like "sale e pepe".
    """
    text = _strip_list(raw or "")
    if env("FW_SPLIT_AND", "true").lower() == "true":
        parts = re.split(r"\s*,\s*|\s+e\s+", text)
    else:
        parts = re.split(r"\s*,\s*", text)
    items: list[str] = []
    seen: set[str] = set()
    for part in parts:
        item = part.strip(" .")
        if item and item.lower() not in seen:
            seen.add(item.lower())
            items.append(_capitalize(item))
    return items


def join_items(items: list[str]) -> str:
    """Join items the Italian way: "a, b e c"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " e " + items[-1]


def say_name(name: str) -> str:
    """A FamilyWall name as Alexa should read it: "Carne & Pesce" -> "Carne e Pesce"."""
    return " ".join(name.replace("&", " e ").split())
