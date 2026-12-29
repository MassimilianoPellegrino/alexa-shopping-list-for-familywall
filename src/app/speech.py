"""Turn what the user said into items, a category and a list, and items back into a sentence."""

import re
from typing import NamedTuple

from app.config import env
from app.languages import Language


class Request(NamedTuple):
    items: list[str]
    category: str | None = None  # None when the user named none
    list_name: str | None = None  # likewise


def _strip_courtesy(text: str, lang: Language) -> str:
    """Drop trailing polite words: "milk please" -> "milk", "latte grazie" -> "latte"."""
    return lang.courtesy.sub("", text).strip()


def _strip_list(text: str, lang: Language) -> str:
    return lang.trailing.sub("", _strip_courtesy(text, lang)).strip()


def _strip_article(item: str, lang: Language) -> str:
    """Drop a leading article: "the milk" -> "milk", "il latte" -> "latte". An article alone stays."""
    return lang.article.sub("", item, count=1).strip() or item


def _capitalize(text: str) -> str:
    return text[0].upper() + text[1:] if text else text


def _name(match: re.Match[str] | None, lang: Language) -> str | None:
    """The category or list name in a match, if there is one."""
    if not match:
        return None
    name = match.group("name") or match.groupdict().get("before") or ""
    return _capitalize(_strip_list(name, lang).strip(" .")) or None


def parse_request(raw: str | None, lang: Language) -> Request:
    """Split "milk and butter to the dairy category on the party list" into its parts.

    The category and the list may come in any order.
    """
    text = lang.affirmation.sub("", _strip_list(raw or "", lang), count=1)
    category = lang.category.match(text)
    named_list = lang.named_list.match(text)
    # The one said last is taken off first, or its words would end up in the other's name
    if category and (not named_list or category.end("items") > named_list.end("items")):
        named_list = lang.named_list.match(_strip_list(category.group("items"), lang))
        text = (named_list or category).group("items")
    elif named_list:
        category = lang.category.match(_strip_list(named_list.group("items"), lang))
        text = (category or named_list).group("items")
    return Request(parse_items(text, lang), _name(category, lang), _name(named_list, lang))


def parse_items(raw: str | None, lang: Language) -> list[str]:
    """Split "milk, bread and eggs" into ["Milk", "Bread", "Eggs"] (deduplicated).

    A leading article is dropped from each item: "the milk and a banana" gives
    ["Milk", "Banana"], so the item matches FamilyWall's catalog and history.
    So are polite words after any item: "milk please, and bread, thanks".

    FW_SPLIT_AND=false splits on commas only, for items like "salt and pepper".
    """
    text = _strip_list(raw or "", lang)
    if env("FW_SPLIT_AND", "true").lower() == "true":
        parts = re.split(r"\s*,\s*|\s+%s\s+" % re.escape(lang.conjunction), text, flags=re.IGNORECASE)
    else:
        parts = re.split(r"\s*,\s*", text)
    items: list[str] = []
    seen: set[str] = set()
    for part in parts:
        item = _strip_article(_strip_courtesy(part, lang).strip(" ."), lang)
        if item and item.lower() not in seen:
            seen.add(item.lower())
            items.append(_capitalize(item))
    return items


def join_items(items: list[str], lang: Language) -> str:
    """Join items as a sentence: "a, b e c", "a, b and c"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " %s " % lang.conjunction + items[-1]


def say_name(name: str, lang: Language) -> str:
    """A FamilyWall name as Alexa should read it: "Dairy & Eggs" -> "Dairy and Eggs"."""
    return " ".join(name.replace("&", " %s " % lang.conjunction).split())
