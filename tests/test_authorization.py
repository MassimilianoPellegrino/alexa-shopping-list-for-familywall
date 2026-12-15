"""Only the configured skill and Alexa users may use the skill (fail closed)."""

import logging

import pytest

from lambda_function import lambda_handler
from tests.helpers import SKILL_ID, USER_ID, launch, speech

DENIED = "Questa skill non e' autorizzata."
WELCOME = "Dimmi cosa aggiungere alla lista, per esempio: aggiungi latte."


@pytest.mark.parametrize(
    "skill_id, user_ids",
    [
        (None, None),
        (SKILL_ID, None),
        (None, USER_ID),
        ("", ""),
        (SKILL_ID, " , "),
    ],
)
def test_rejects_everything_when_not_configured(monkeypatch, skill_id, user_ids):
    if skill_id is not None:
        monkeypatch.setenv("ALEXA_SKILL_ID", skill_id)
    if user_ids is not None:
        monkeypatch.setenv("ALEXA_USER_IDS", user_ids)
    assert speech(lambda_handler(launch())) == DENIED


def test_accepts_the_configured_skill_and_user(alexa_allowed):
    assert speech(lambda_handler(launch())) == WELCOME


def test_rejects_another_skill(alexa_allowed):
    assert speech(lambda_handler(launch(skill_id="amzn1.ask.skill.other"))) == DENIED


def test_rejects_another_user(alexa_allowed):
    assert speech(lambda_handler(launch(user_id="amzn1.ask.account.stranger"))) == DENIED


def test_rejects_a_request_without_user(alexa_allowed):
    assert speech(lambda_handler(launch(user_id=None))) == DENIED


def test_accepts_any_user_of_a_comma_separated_list(monkeypatch):
    monkeypatch.setenv("ALEXA_SKILL_ID", SKILL_ID)
    monkeypatch.setenv("ALEXA_USER_IDS", " amzn1.ask.account.partner , %s " % USER_ID)
    assert speech(lambda_handler(launch())) == WELCOME


def test_reads_ids_from_context_when_there_is_no_session(alexa_allowed):
    event = {
        "context": {
            "System": {
                "application": {"applicationId": SKILL_ID},
                "user": {"userId": USER_ID},
            }
        },
        "request": {"type": "LaunchRequest"},
    }
    assert speech(lambda_handler(event)) == WELCOME


def test_rejected_requests_log_the_caller_user_id(alexa_allowed, caplog):
    with caplog.at_level(logging.WARNING):
        lambda_handler(launch(user_id="amzn1.ask.account.stranger"))
    assert "amzn1.ask.account.stranger" in caplog.text


def test_missing_configuration_still_logs_the_caller_user_id(caplog):
    with caplog.at_level(logging.ERROR):
        lambda_handler(launch())
    assert USER_ID in caplog.text
