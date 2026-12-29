"""Speech parsing, in English and then in Italian. Every test names its language."""

import pytest

from app.languages import ENGLISH, ITALIAN
from app.speech import join_items, parse_items, parse_request, say_name

# -- English ---------------------------------------------------------------


def test_english_splits_on_commas_and_the_word_and():
    assert parse_items("milk, bread and eggs to my shopping list", ENGLISH) == ["Milk", "Bread", "Eggs"]


@pytest.mark.parametrize(
    "spoken",
    [
        "milk to the list",
        "milk on my list",
        "milk to my grocery list",
        "milk to the shopping list",
    ],
)
def test_english_strips_a_trailing_list_phrase(spoken):
    assert parse_items(spoken, ENGLISH) == ["Milk"]


def test_english_removes_duplicates_ignoring_case():
    assert parse_items("milk, Milk and MILK", ENGLISH) == ["Milk"]


def test_english_keeps_multi_word_items_and_capitalises_only_the_first_letter():
    assert parse_items("olive oil and toilet paper", ENGLISH) == ["Olive oil", "Toilet paper"]


def test_english_does_not_split_inside_words():
    assert parse_items("brandy, sandwiches", ENGLISH) == ["Brandy", "Sandwiches"]


@pytest.mark.parametrize(
    "spoken",
    [
        "milk and butter to the dairy category",
        "milk and butter in the dairy category",
        "milk and butter in category dairy",
        "milk and butter under the category dairy",
        "milk and butter to the dairy category on my shopping list",
    ],
)
def test_english_category_forms(spoken):
    assert parse_request(spoken, ENGLISH) == (["Milk", "Butter"], "Dairy", None)


def test_english_the_last_preposition_starts_the_category():
    assert parse_request("cheese on toast to the snacks category", ENGLISH) == (
        ["Cheese on toast"],
        "Snacks",
        None,
    )


def test_english_without_a_category():
    assert parse_request("milk in a bottle", ENGLISH) == (["Milk in a bottle"], None, None)


@pytest.mark.parametrize(
    "spoken, items",
    [
        ("the milk and a banana", ["Milk", "Banana"]),
        ("some eggs, an apple and bread", ["Eggs", "Apple", "Bread"]),
        ("yes, add the milk", ["Milk"]),
        ("yeah put bread", ["Bread"]),
        ("yesterday's paper and anchovies", ["Yesterday's paper", "Anchovies"]),
    ],
)
def test_english_drops_articles_and_a_leading_yes(spoken, items):
    assert parse_request(spoken, ENGLISH) == (items, None, None)


@pytest.mark.parametrize(
    "spoken, items, category",
    [
        ("breadsticks please", ["Breadsticks"], None),
        ("breadsticks, thank you", ["Breadsticks"], None),
        ("milk and bread please thanks a lot", ["Milk", "Bread"], None),
        ("milk please and bread and thanks Alexa", ["Milk", "Bread"], None),
        ("milk to my shopping list please", ["Milk"], None),
        ("milk please to my shopping list", ["Milk"], None),
        ("milk to the dairy category please", ["Milk"], "Dairy"),
        ("milk please to the dairy category", ["Milk"], "Dairy"),
        ("thank you cards", ["Thank you cards"], None),
        ("thank you", [], None),
        ("yes please", [], None),
    ],
)
def test_english_drops_trailing_polite_words(spoken, items, category):
    assert parse_request(spoken, ENGLISH) == (items, category, None)


def test_english_a_yes_alone_is_nothing_to_add():
    assert parse_request("yes", ENGLISH) == ([], None, None)


def test_english_split_on_and_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert parse_items("salt and pepper, milk", ENGLISH) == ["Salt and pepper", "Milk"]


@pytest.mark.parametrize("spoken", [None, "", "   ", " , .", "to my shopping list"])
def test_english_nothing_to_add(spoken):
    assert parse_items(spoken, ENGLISH) == []


def test_english_joins_and_reads_names():
    assert join_items([], ENGLISH) == ""
    assert join_items(["Milk"], ENGLISH) == "Milk"
    assert join_items(["Milk", "Bread", "Eggs"], ENGLISH) == "Milk, Bread and Eggs"
    assert say_name("Dairy & Eggs", ENGLISH) == "Dairy and Eggs"


# -- Italian: "e" means "and" ---------------------------------------------


def test_italian_splits_on_commas_and_the_word_e():
    assert parse_items("latte, pane e uova", ITALIAN) == ["Latte", "Pane", "Uova"]


@pytest.mark.parametrize(
    "spoken",
    [
        "latte alla lista della spesa",
        "latte nella mia lista",
        "latte sulla spesa",
        "latte in lista",
        "latte alla lista",
    ],
)
def test_italian_strips_a_trailing_list_phrase(spoken):
    assert parse_items(spoken, ITALIAN) == ["Latte"]


def test_italian_keeps_multi_word_items():
    assert parse_items("olio d'oliva e carta igienica", ITALIAN) == ["Olio d'oliva", "Carta igienica"]


def test_italian_does_not_split_inside_words():
    assert parse_items("pere, mele", ITALIAN) == ["Pere", "Mele"]


@pytest.mark.parametrize(
    "spoken, items",
    [
        ("il latte", ["Latte"]),
        ("una bacinella", ["Bacinella"]),
        ("il latte e una bacinella", ["Latte", "Bacinella"]),
        ("lo zucchero, gli spaghetti e i pomodori", ["Zucchero", "Spaghetti", "Pomodori"]),
        ("dello zucchero e delle mele", ["Zucchero", "Mele"]),
        ("l'acqua e un'arancia", ["Acqua", "Arancia"]),
        ("latte, la bacinella e formaggio e il pollo", ["Latte", "Bacinella", "Formaggio", "Pollo"]),
        ("il latte e latte", ["Latte"]),
    ],
)
def test_italian_drops_a_leading_article_from_each_item(spoken, items):
    assert parse_items(spoken, ITALIAN) == items


def test_italian_keeps_words_that_only_start_like_an_article():
    assert parse_items("lievito, uova e insalata", ITALIAN) == ["Lievito", "Uova", "Insalata"]


def test_italian_an_item_that_is_only_an_article_stays():
    assert parse_items("la", ITALIAN) == ["La"]


def test_italian_drops_the_article_before_a_category():
    assert parse_request("il latte nella categoria colazione", ITALIAN) == (["Latte"], "Colazione", None)


@pytest.mark.parametrize(
    "spoken",
    ["sì pane", "sì, pane", "si aggiungi pane", "sì, aggiungi il pane", "ok metti pane", "Ok, pane"],
)
def test_italian_drops_a_leading_yes(spoken):
    assert parse_request(spoken, ITALIAN) == (["Pane"], None, None)


@pytest.mark.parametrize(
    "spoken, items, category",
    [
        ("grissini grazie", ["Grissini"], None),
        ("grissini, per favore", ["Grissini"], None),
        ("latte e pane per piacere grazie mille", ["Latte", "Pane"], None),
        ("latte per favore e pane e grazie Alexa", ["Latte", "Pane"], None),
        ("latte alla lista della spesa grazie", ["Latte"], None),
        ("latte grazie alla lista della spesa", ["Latte"], None),
        ("latte nella categoria latticini per cortesia", ["Latte"], "Latticini"),
        ("latte per favore nella categoria latticini", ["Latte"], "Latticini"),
        ("grazie", [], None),
        ("sì grazie", [], None),
    ],
)
def test_italian_drops_trailing_polite_words(spoken, items, category):
    assert parse_request(spoken, ITALIAN) == (items, category, None)


def test_english_and_italian_polite_words_take_their_conjunction_away(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert parse_items("salt and pepper and thanks", ENGLISH) == ["Salt and pepper"]
    assert parse_items("sale e pepe e grazie", ITALIAN) == ["Sale e pepe"]


def test_italian_a_yes_alone_is_nothing_to_add():
    assert parse_request("sì", ITALIAN) == ([], None, None)


def test_italian_keeps_words_that_only_start_like_yes():
    assert parse_items("sicilia, okra", ITALIAN) == ["Sicilia", "Okra"]


def test_italian_split_on_e_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert parse_items("sale e pepe, latte", ITALIAN) == ["Sale e pepe", "Latte"]


def test_italian_a_list_phrase_alone_is_nothing_to_add():
    assert parse_items("alla lista della spesa", ITALIAN) == []


@pytest.mark.parametrize(
    "items, spoken",
    [
        (["Latte", "Pane"], "Latte e Pane"),
        (["Latte", "Pane", "Uova"], "Latte, Pane e Uova"),
    ],
)
def test_italian_join(items, spoken):
    assert join_items(items, ITALIAN) == spoken


@pytest.mark.parametrize(
    "spoken",
    [
        "latte e burro nella categoria latticini",
        "latte e burro in categoria latticini",
        "latte e burro sotto la categoria latticini",
        "latte e burro alla lista della spesa nella categoria latticini",
        "latte e burro nella categoria latticini alla lista della spesa",
    ],
)
def test_italian_category_forms(spoken):
    assert parse_request(spoken, ITALIAN) == (["Latte", "Burro"], "Latticini", None)


def test_italian_a_category_name_keeps_its_e():
    assert parse_request("mozzarella nella categoria latte e formaggi", ITALIAN) == (
        ["Mozzarella"],
        "Latte e formaggi",
        None,
    )


@pytest.mark.parametrize(
    "spoken, expected",
    [
        ("milk to the party list", (["Milk"], None, "Party")),
        ("milk and bread on my party shopping list please", (["Milk", "Bread"], None, "Party")),
        ("milk to the list called summer party", (["Milk"], None, "Summer party")),
        ("milk to the to do list", (["Milk"], None, "To do")),
        ("milk to the party list on family wall", (["Milk"], None, "Party")),
        ("milk to the dairy category on the party list", (["Milk"], "Dairy", "Party")),
        ("milk to the party list in the dairy category", (["Milk"], "Dairy", "Party")),
        ("to the party list", ([], None, "Party")),
        # The default list, not one with a name
        ("milk to the family wall shopping list", (["Milk"], None, None)),
        ("milk to my grocery list on family wall", (["Milk"], None, None)),
        # Not a list
        ("milk to party", (["Milk to party"], None, None)),
    ],
)
def test_english_a_list_can_be_named(spoken, expected):
    assert parse_request(spoken, ENGLISH) == expected


@pytest.mark.parametrize(
    "spoken, expected",
    [
        ("candele alla lista festa", (["Candele"], None, "Festa")),
        ("candele e torta nella mia lista festa grazie", (["Candele", "Torta"], None, "Festa")),
        ("latte alla lista della spesa casa al mare", (["Latte"], None, "Casa al mare")),
        ("latte alla lista casa al mare di family wall", (["Latte"], None, "Casa al mare")),
        ("latte alla lista casa al mare nella categoria frutta", (["Latte"], "Frutta", "Casa al mare")),
        ("latte nella categoria frutta alla lista casa al mare", (["Latte"], "Frutta", "Casa al mare")),
        ("alla lista festa", ([], None, "Festa")),
        # The default list, not one with a name
        ("latte alla lista della spesa di family wall", (["Latte"], None, None)),
        ("latte alla lista di family wall", (["Latte"], None, None)),
        ("latte alla lista degli acquisti", (["Latte"], None, None)),
        ("latte alla lista spesa", (["Latte"], None, None)),
        ("latte alla lista shopping", (["Latte"], None, None)),
        ("latte alla lista spesa casa al mare", (["Latte"], None, "Spesa casa al mare")),
        # Not a list
        ("latte a festa", (["Latte a festa"], None, None)),
        ("latte in lista e pane", (["Latte in lista", "Pane"], None, None)),
    ],
)
def test_italian_a_list_can_be_named(spoken, expected):
    assert parse_request(spoken, ITALIAN) == expected


def test_italian_without_a_category():
    assert parse_request("latte, pane e uova alla lista", ITALIAN) == (["Latte", "Pane", "Uova"], None, None)


def test_italian_a_category_without_items_leaves_nothing_to_add():
    assert parse_request("nella categoria frutta", ITALIAN) == ([], "Frutta", None)


def test_italian_an_empty_category_name_is_no_category():
    assert parse_request("latte nella categoria", ITALIAN) == (["Latte"], None, None)


def test_italian_reads_ampersands_as_e():
    assert say_name("Carne & Pesce", ITALIAN) == "Carne e Pesce"
