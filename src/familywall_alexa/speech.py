"""Turn what the user said (Italian) into items, and items back into a sentence."""

import re

from familywall_alexa.config import env

# Strips a trailing "alla lista della spesa", "nella mia lista", "in spesa"...
# Also when it is all that was said, so it never becomes an item itself.
_TRAILING = re.compile(
    r"(?:^|\s+)(?:alla|nella|sulla|in)\s+(?:mia\s+)?(?:lista(?:\s+della\s+spesa)?|spesa)\s*$",
    re.IGNORECASE,
)


def parse_items(raw: str | None) -> list[str]:
    """Split "latte, pane e uova" into ["Latte", "Pane", "Uova"] (deduplicated).

    FW_SPLIT_AND=false splits on commas only, for items like "sale e pepe".
    """
    text = _TRAILING.sub("", (raw or "").strip())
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
            items.append(item[0].upper() + item[1:])
    return items


def join_items(items: list[str]) -> str:
    """Join items the Italian way: "a, b e c"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " e " + items[-1]
