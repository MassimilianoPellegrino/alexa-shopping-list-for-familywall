import pytest

import lambda_function as lf


def test_splits_on_commas_and_the_word_e():
    assert lf.parse_items("latte, pane e uova") == ["Latte", "Pane", "Uova"]


@pytest.mark.parametrize("spoken", [
    "latte alla lista della spesa",
    "latte nella mia lista",
    "latte sulla spesa",
    "latte in lista",
    "latte alla lista",
])
def test_strips_a_trailing_list_phrase(spoken):
    assert lf.parse_items(spoken) == ["Latte"]


def test_removes_duplicates_ignoring_case():
    assert lf.parse_items("latte, Latte e LATTE") == ["Latte"]


def test_keeps_multi_word_items_and_capitalises_only_the_first_letter():
    assert lf.parse_items("olio d'oliva e carta igienica") == ["Olio d'oliva", "Carta igienica"]


def test_does_not_split_inside_words():
    assert lf.parse_items("pere, mele") == ["Pere", "Mele"]


def test_split_on_e_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("FW_SPLIT_AND", "false")
    assert lf.parse_items("sale e pepe, latte") == ["Sale e pepe", "Latte"]


@pytest.mark.parametrize("spoken", [None, "", "   ", " , .", "alla lista della spesa"])
def test_nothing_to_add(spoken):
    assert lf.parse_items(spoken) == []


@pytest.mark.parametrize("items, spoken", [
    ([], ""),
    (["Latte"], "Latte"),
    (["Latte", "Pane"], "Latte e Pane"),
    (["Latte", "Pane", "Uova"], "Latte, Pane e Uova"),
])
def test_join_reads_like_italian(items, spoken):
    assert lf._join(items) == spoken
