"""The command line used for local testing, against the fake server."""

import os

import lambda_function
from tests.fake_familywall import _task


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
        task = _task(n, text, category, "2026-12-01T10:00:00.000Z", list_id)
        fw.tasks.append(fw._touch({**task, "complete": "false"}))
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
        "# comment\nFW_LIST_NAME=from-file\nFW_LIST_ID = abc \nnot a pair\n", encoding="utf-8"
    )
    monkeypatch.setenv("FW_LIST_NAME", "from-env")
    monkeypatch.delenv("FW_LIST_ID", raising=False)
    lambda_function._load_dotenv(str(env_file))
    monkeypatch.setenv("FW_LIST_ID", os.environ["FW_LIST_ID"])  # undone after the test
    assert os.environ["FW_LIST_NAME"] == "from-env"
    assert os.environ["FW_LIST_ID"] == "abc"
