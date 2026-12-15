import pytest

from familywall_alexa.languages import ENGLISH
from familywall_alexa.speech import join_items, parse_items, parse_request, say_name


def test_splits_on_commas_and_the_word_e():
    assert parse_items("latte, pane e uova") == ["Latte", "Pane", "Uova"]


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
def test_strips_a_trailing_list_phrase(spoken):
    assert parse_items(spoken) == ["Latte"]


def test_removes_duplicates_ignoring_case():
    assert parse_items("latte, Latte e LATTE") == ["Latte"]


def test_keeps_multi_word_items_and_capitalises_only_the_first_letter():
    assert parse_items("olio d'oliva e carta igienica") == ["Olio d'oliva", "Carta igienica"]


def test_does_not_split_inside_words():
    assert parse_items("pere, mele") == ["Pere", "Mele"]


def test_split_on_e_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert parse_items("sale e pepe, latte") == ["Sale e pepe", "Latte"]


@pytest.mark.parametrize("spoken", [None, "", "   ", " , .", "alla lista della spesa"])
def test_nothing_to_add(spoken):
    assert parse_items(spoken) == []


@pytest.mark.parametrize(
    "items, spoken",
    [
        ([], ""),
        (["Latte"], "Latte"),
        (["Latte", "Pane"], "Latte e Pane"),
        (["Latte", "Pane", "Uova"], "Latte, Pane e Uova"),
    ],
)
def test_join_reads_like_italian(items, spoken):
    assert join_items(items) == spoken


# -- the category ----------------------------------------------------------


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
def test_a_category_is_separated_from_the_items(spoken):
    assert parse_request(spoken) == (["Latte", "Burro"], "Latticini")


def test_a_category_name_keeps_its_e():
    assert parse_request("mozzarella nella categoria latte e formaggi") == (
        ["Mozzarella"],
        "Latte e formaggi",
    )


def test_without_a_category_the_items_are_parsed_as_usual():
    assert parse_request("latte, pane e uova alla lista") == (["Latte", "Pane", "Uova"], None)


def test_a_category_without_items_leaves_nothing_to_add():
    assert parse_request("nella categoria frutta") == ([], "Frutta")


def test_an_empty_category_name_is_no_category():
    assert parse_request("latte nella categoria") == (["Latte"], None)


def test_ampersands_are_read_as_e():
    assert say_name("Carne & Pesce") == "Carne e Pesce"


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
    assert parse_request(spoken, ENGLISH) == (["Milk", "Butter"], "Dairy")


def test_english_the_last_preposition_starts_the_category():
    assert parse_request("cheese on toast to the snacks category", ENGLISH) == (["Cheese on toast"], "Snacks")


def test_english_without_a_category():
    assert parse_request("milk in a bottle", ENGLISH) == (["Milk in a bottle"], None)


def test_english_split_on_and_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert parse_items("salt and pepper, milk", ENGLISH) == ["Salt and pepper", "Milk"]


def test_english_joins_and_reads_names():
    assert join_items(["Milk", "Bread", "Eggs"], ENGLISH) == "Milk, Bread and Eggs"
    assert say_name("Dairy & Eggs", ENGLISH) == "Dairy and Eggs"
