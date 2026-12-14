"""The command line used for local testing, against the fake server."""

import os

import lambda_function


def test_list_prints_every_list(fw, capsys):
    assert lambda_function.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "SHOPPING_LIST" in out and "Spesa" in out and "list-2" in out


def test_add_parses_and_adds(fw, capsys):
    assert lambda_function.main(["add", "latte e pane"]) == 0
    assert fw.created == [("list-1", "Latte"), ("list-1", "Pane")]
    assert "Added to 'Spesa'" in capsys.readouterr().out


def test_no_command_prints_the_usage(capsys):
    assert lambda_function.main([]) == 0
    assert "Command line usage" in capsys.readouterr().out


def test_an_unknown_command_fails(capsys):
    assert lambda_function.main(["delete"]) == 1


def test_dotenv_does_not_override_the_environment(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nFW_LIST_NAME=from-file\nFW_LIST_ID = abc \nnot a pair\n",
                        encoding="utf-8")
    monkeypatch.setenv("FW_LIST_NAME", "from-env")
    monkeypatch.delenv("FW_LIST_ID", raising=False)
    lambda_function._load_dotenv(str(env_file))
    monkeypatch.setenv("FW_LIST_ID", os.environ["FW_LIST_ID"])  # undone after the test
    assert os.environ["FW_LIST_NAME"] == "from-env"
    assert os.environ["FW_LIST_ID"] == "abc"
