"""Matching spoken words to categories and to FamilyWall's suggestions."""

import pytest

from app.categories import Category, best_match, build_index, key, lookup, might_match, normalize
from app.synonyms import SYNONYMS

CATEGORIES = [
    Category("c/400", "Frutta & Verdura"),
    Category("c/401", "Carne & Pesce"),
    Category("c/403", "Latte & Formaggi"),
    Category("c/404", "Piatti pronti & Surgelati"),
    Category("c/408", "Snack & Dolci"),
    Category("c/410", "Casa"),
    Category("c/411", "Fai da te & Giardino"),
    Category("c/9001", "Farmaci \U0001f48a"),
    Category("c/9002", "Festa di compleanno"),
]


def test_normalize_drops_case_accents_punctuation_and_emoji():
    assert normalize("  Caffè & Tè \U0001f375!! ") == "caffe te"


@pytest.mark.parametrize(
    "a, b",
    [
        ("Mozzarelle", "mozzarella"),
        ("Uova", "uovo"),
        ("Apples", "apple"),
        ("Tomatoes", "tomato"),
        ("Cibo per cani", "cibo cane"),
    ],
)
def test_item_keys_ignore_plurals_and_filler_words(a, b):
    assert key(a) == key(b)


@pytest.mark.parametrize(
    "spoken, expected",
    [
        ("casa", "Casa"),  # same name
        ("latte e formaggi", "Latte & Formaggi"),  # & said as "e"
        ("verdure e frutta", "Frutta & Verdura"),  # same words, any order, up to plurals
        ("frutta", "Frutta & Verdura"),  # a word of the name
        ("verdure", "Frutta & Verdura"),
        ("surgelati", "Piatti pronti & Surgelati"),
        ("dolce", "Snack & Dolci"),
        ("farmacia", "Farmaci \U0001f48a"),  # the family's own category, emoji ignored
        ("compleanno", "Festa di compleanno"),
        ("formagi", "Latte & Formaggi"),  # misheard
        ("giardinaggio", None),  # not close enough: a new category
        ("latticini", None),
        ("te", None),  # tea: too short to be part of DIY ("Fai da te")
        ("cane", None),  # dog: too short to be a misheard meat ("carne")
        ("", None),
    ],
)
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
    assert lookup(index, "Pesci") is None  # same key as both: no guess
    assert lookup(index, "Mozzarelle") == "403"  # unambiguous key
    assert lookup(index, "Detersivo") is None


# -- synonyms of the built-in categories ------------------------------------

# The built-in shopping categories, as FamilyWall names them.
BUILT_IN = {
    "it": {
        "400": "Frutta & Verdura",
        "401": "Carne & Pesce",
        "402": "Panetteria",
        "403": "Latte & Formaggi",
        "404": "Piatti pronti & Surgelati",
        "405": "Pasta, Riso & Cereali",
        "406": "Bevande",
        "407": "Ingredienti & Spezie",
        "408": "Snack & Dolci",
        "409": "Bellezza & Igiene",
        "410": "Casa",
        "411": "Fai da te & Giardino",
        "412": "Animali",
    },
    "en": {
        "300": "Fruits & Vegetables",
        "301": "Meat",
        "302": "Fish & Seafood",
        "303": "Bakery",
        "304": "Dairy & Eggs",
        "305": "Frozen",
        "306": "Beverages",
        "307": "Pasta, Rice & Beans",
        "308": "Canned Foods",
        "309": "Deli & Prepared Food",
        "310": "Sauces & Condiments",
        "311": "Cereal & Breakfast",
        "312": "Snacks",
        "313": "Baking & Cooking",
        "314": "Health & Beauty",
        "315": "Baby",
        "316": "Household",
        "317": "Pets",
        "318": "Home & Garden",
    },
}


def _built_in(language):
    return [Category(number, name, SYNONYMS.get(number, ())) for number, name in BUILT_IN[language].items()]


@pytest.mark.parametrize(
    "text, expected",
    [("Apple", True), ("red apples", True), ("Caffè", True), ("Bread", False), ("", False)],
)
def test_might_match_only_rules_out_names_that_cannot_match(text, expected):
    """Accented names are always kept: they need normalizing before they can be compared."""
    assert might_match(["apples"])(text) == expected


def test_synonyms_exist_only_for_built_in_categories():
    numbers = {n for names in BUILT_IN.values() for n in names}
    assert set(SYNONYMS) <= numbers


@pytest.mark.parametrize("language", sorted(BUILT_IN))
def test_every_name_and_synonym_leads_to_its_own_category(language):
    cats = _built_in(language)
    for cat in cats:
        for said in (cat.name, *cat.synonyms):
            found = best_match(said, cats)
            assert found is not None and found.id == cat.id, (said, found)


@pytest.mark.parametrize(
    "said, expected",
    [
        ("latticini", "Latte & Formaggi"),
        ("pulizie", "Casa"),
        ("bibite", "Bevande"),
        ("detersivi", "Casa"),
    ],
)
def test_synonyms_find_italian_categories(said, expected):
    match = best_match(said, _built_in("it"))
    assert match is not None and match.name == expected


def test_a_name_beats_a_synonym():
    """The family's own "Bagno" wins over "bagno", a synonym of Bellezza & Igiene."""
    cats = [*_built_in("it"), Category("own", "Bagno")]
    assert best_match("bagno", cats) == Category("own", "Bagno")
