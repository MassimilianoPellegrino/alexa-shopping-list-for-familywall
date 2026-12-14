"""Matching spoken words to categories and to FamilyWall's suggestions."""

import pytest

from familywall_alexa.categories import Category, best_match, build_index, key, lookup, normalize

CATEGORIES = [
    Category("c/400", "Frutta & Verdura"),
    Category("c/401", "Carne & Pesce"),
    Category("c/403", "Latte & Formaggi"),
    Category("c/404", "Piatti pronti & Surgelati"),
    Category("c/408", "Snack & Dolci"),
    Category("c/410", "Casa"),
    Category("c/411", "Fai da te & Giardino"),
    Category("c/9001", "Farmaci \U0001f48a"),
    Category("c/9002", "Cose per pizza"),
]


def test_normalize_drops_case_accents_punctuation_and_emoji():
    assert normalize("  Caffè & Tè \U0001f375!! ") == "caffe te"


@pytest.mark.parametrize("a, b", [
    ("Mozzarelle", "mozzarella"),
    ("Uova", "uovo"),
    ("Apples", "apple"),
    ("Tomatoes", "tomato"),
    ("Cibo per cani", "cibo cane"),
])
def test_item_keys_ignore_plurals_and_filler_words(a, b):
    assert key(a) == key(b)


@pytest.mark.parametrize("spoken, expected", [
    ("casa", "Casa"),                          # same name
    ("latte e formaggi", "Latte & Formaggi"),  # & said as "e"
    ("verdure e frutta", "Frutta & Verdura"),  # same words, any order, up to plurals
    ("frutta", "Frutta & Verdura"),            # a word of the name
    ("verdure", "Frutta & Verdura"),
    ("surgelati", "Piatti pronti & Surgelati"),
    ("dolce", "Snack & Dolci"),
    ("farmacia", "Farmaci \U0001f48a"),        # the family's own category, emoji ignored
    ("pizza", "Cose per pizza"),
    ("formagi", "Latte & Formaggi"),           # misheard
    ("giardinaggio", None),                    # not close enough: a new category
    ("latticini", None),
    ("te", None),                              # too short to be part of "Fai da te"
    ("", None),
])
def test_best_match(spoken, expected):
    found = best_match(spoken, CATEGORIES)
    assert (found.name if found else None) == expected


def test_the_shortest_containing_name_wins():
    cats = [Category("a", "Latte & Formaggi"), Category("b", "Latte")]
    assert best_match("latte", cats) == Category("b", "Latte")


def test_lookup_prefers_the_exact_name_and_skips_ambiguous_keys():
    index = build_index([("Pesca", "400"), ("Pesce", "401"), ("Mozzarella", "403")])
    assert lookup(index, "pesca") == "400"
    assert lookup(index, "Pesce") == "401"
    assert lookup(index, "Pesci") is None        # same key as both: no guess
    assert lookup(index, "Mozzarelle") == "403"  # unambiguous key
    assert lookup(index, "Detersivo") is None
