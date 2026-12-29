"""The command line used for local testing, against the fake server."""

import io
import os

import pytest

import lambda_function


def test_list_prints_every_list(fw, capsys):
    assert lambda_function.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "SHOPPING_LIST" in out and "Spesa settimanale" in out and "taskList/42_3" in out


def test_items_prints_what_is_still_to_buy(fw, capsys):
    """Not the items already ticked off, nor those of other lists."""
    open_items = [
        ("Extra soft kitchen paper, large pack", 410, "taskList/42_2"),
        ("Cheddar", 304, "taskList/42_2"),
        ("Aspirin", None, "taskList/42_2"),
        ("Call the plumber", None, "taskList/42_3"),
    ]
    for n, (text, category, list_id) in enumerate(open_items, start=101):
        fw.add_open_task(n, text, category, list_id)
    assert lambda_function.main(["items"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Extra soft kitchen paper, large pack  Casa",
        "Cheddar                               Dairy & Eggs",
        "Aspirin                               -",
    ]


def test_items_prints_nothing_when_everything_is_bought(fw, capsys):
    assert lambda_function.main(["items"]) == 0
    assert capsys.readouterr().out == ""


def test_categories_prints_the_ones_that_can_be_named(fw, capsys):
    assert lambda_function.main(["categories"]) == 0
    out = capsys.readouterr().out
    assert "Dairy & Eggs" in out and "Farmaci" in out
    assert "Latte & Formaggi" not in out


def test_categories_in_another_language(fw, capsys):
    assert lambda_function.main(["categories", "it-IT"]) == 0
    out = capsys.readouterr().out
    assert "Latte & Formaggi" in out and "Dairy & Eggs" not in out


def test_add_parses_and_adds(fw, capsys):
    assert lambda_function.main(["add", "milk and bread"]) == 0
    assert fw.created == [("taskList/42_2", "Milk"), ("taskList/42_2", "Bread")]
    assert "Added to 'the shopping list'" in capsys.readouterr().out


def test_add_with_a_category(fw, capsys):
    assert lambda_function.main(["add", "butter to the dairy category"]) == 0
    assert "Category: Dairy & Eggs" in capsys.readouterr().out


def test_add_in_another_language(fw, capsys):
    assert lambda_function.main(["add", "burro nella categoria formaggi", "it-IT"]) == 0
    assert "Category: Latte & Formaggi" in capsys.readouterr().out


def test_add_says_what_was_already_there(fw, capsys):
    lambda_function.main(["add", "soap"])
    assert lambda_function.main(["add", "soap and milk"]) == 0
    assert "['Milk']\nAlready in the list: ['Soap']" in capsys.readouterr().out


def test_move_changes_the_category_of_an_item(fw, capsys):
    lambda_function.main(["add", "soap"])
    assert lambda_function.main(["move", "soap", "household"]) == 0
    assert "Moved 'Soap' to 'Household'" in capsys.readouterr().out


def test_move_in_another_language(fw, capsys):
    lambda_function.main(["add", "sapone", "it-IT"])
    assert lambda_function.main(["move", "sapone", "pulizie", "it-IT"]) == 0
    assert "Moved 'Sapone' to 'Casa'" in capsys.readouterr().out


def test_a_move_that_finds_nothing_says_why(fw, capsys):
    assert lambda_function.main(["move", "soap", "household"]) == 1
    assert "Not moved: no item to buy is called 'soap'" in capsys.readouterr().err


def test_rename_changes_the_name_and_keeps_the_category(fw, capsys):
    lambda_function.main(["add", "soap to the household category"])
    assert lambda_function.main(["rename", "soap", "Hand soap"]) == 0
    assert "Renamed 'Soap' to 'Hand soap'" in capsys.readouterr().out
    lambda_function.main(["items"])
    assert capsys.readouterr().out == "Hand soap  Household\n"


def test_rename_can_change_only_the_capitals(fw, capsys):
    lambda_function.main(["add", "soap"])
    assert lambda_function.main(["rename", "soap", "SOAP"]) == 0
    assert "Renamed 'Soap' to 'SOAP'" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("name", "new_name", "reason"),
    [
        ("soap", "MILK", "'Milk' is already in the list"),
        ("soap", " ", "the new name is empty"),
        ("Candeline", "Candele", "no item to buy is called 'Candeline'"),  # already bought
    ],
)
def test_a_rename_that_would_go_wrong_is_refused(fw, capsys, name, new_name, reason):
    lambda_function.main(["add", "soap and milk"])
    assert lambda_function.main(["rename", name, new_name]) == 1
    assert "Not renamed: " + reason in capsys.readouterr().err
    assert fw.calls_to("taskupdate2") == []


def _answer(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def test_delete_removes_only_the_named_item(fw, capsys, monkeypatch):
    lambda_function.main(["add", "soap and milk"])
    _answer(monkeypatch, "y\n")
    assert lambda_function.main(["delete", "soap"]) == 0
    out = capsys.readouterr().out
    assert "Delete 'Soap' for good?" in out and "Deleted 'Soap'" in out
    lambda_function.main(["items"])
    assert capsys.readouterr().out.split() == ["Milk", "Dairy", "&", "Eggs"]


@pytest.mark.parametrize("answer", ["\n", "n\n", "soap\n", ""])  # "": nobody at the terminal
def test_delete_needs_a_yes(fw, capsys, monkeypatch, answer):
    lambda_function.main(["add", "soap"])
    _answer(monkeypatch, answer)
    assert lambda_function.main(["delete", "soap"]) == 1
    assert "Nothing deleted" in capsys.readouterr().out
    assert fw.calls_to("metadelete") == []


def test_delete_leaves_items_already_bought_alone(fw, capsys, monkeypatch):
    """They tell the skill which category an item goes to."""
    _answer(monkeypatch, "y\n")
    assert lambda_function.main(["delete", "Candeline"]) == 1
    assert "Not deleted: no item to buy is called 'Candeline'" in capsys.readouterr().err
    assert fw.calls_to("metadelete") == []


def test_delete_stops_when_two_items_have_the_same_name(fw, capsys, monkeypatch):
    fw.add_open_task(101, "Soap")
    fw.add_open_task(102, "Soap")
    _answer(monkeypatch, "y\n")
    assert lambda_function.main(["delete", "soap"]) == 1
    assert "Not deleted: 2 items to buy are called 'soap'" in capsys.readouterr().err
    assert fw.calls_to("metadelete") == []


def test_delete_does_not_claim_a_deletion_that_did_not_happen(fw, capsys, monkeypatch):
    lambda_function.main(["add", "soap"])
    fw.odd_answers["metadelete"] = "false"
    _answer(monkeypatch, "y\n")
    assert lambda_function.main(["delete", "soap"]) == 1
    captured = capsys.readouterr()
    assert "did not confirm" in captured.err and "Deleted" not in captured.out


def test_no_command_prints_the_usage(capsys):
    assert lambda_function.main([]) == 0
    assert "Command line usage" in capsys.readouterr().out


def test_an_unknown_command_fails(capsys):
    assert lambda_function.main(["delete"]) == 1


def test_a_missing_dotenv_is_fine(tmp_path, monkeypatch):
    """A fresh clone has no .env: the variables come from the environment."""
    monkeypatch.setenv("FW_LIST_NAME", "from-env")
    lambda_function._load_dotenv(str(tmp_path / ".env"))
    assert os.environ["FW_LIST_NAME"] == "from-env"


def test_dotenv_does_not_override_the_environment(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\nFW_LIST_NAME=from-file\nFW_SPLIT_AND = abc \nnot a pair\n", encoding="utf-8"
    )
    monkeypatch.setenv("FW_LIST_NAME", "from-env")
    monkeypatch.delenv("FW_SPLIT_AND", raising=False)
    lambda_function._load_dotenv(str(env_file))
    monkeypatch.setenv("FW_SPLIT_AND", os.environ["FW_SPLIT_AND"])  # undone after the test
    assert os.environ["FW_LIST_NAME"] == "from-env"
    assert os.environ["FW_SPLIT_AND"] == "abc"
