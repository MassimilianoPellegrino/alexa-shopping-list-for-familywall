"""End to end: Alexa event in, spoken answer out, tasks on the fake FamilyWall."""

import pytest

import lambda_function as lf
from tests.helpers import alexa_event, ends_session, intent, launch, speech


@pytest.fixture(autouse=True)
def _allowed(alexa_allowed):
    pass


def test_launch_asks_what_to_add_and_keeps_listening():
    response = lf.lambda_handler(launch())
    assert speech(response).startswith("Dimmi cosa aggiungere")
    assert ends_session(response) is False


def test_help_explains_and_keeps_listening():
    response = lf.lambda_handler(intent("AMAZON.HelpIntent"))
    assert "aggiungi latte e pane" in speech(response)
    assert ends_session(response) is False


@pytest.mark.parametrize("name", [
    "AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent",
])
def test_stop_says_goodbye(name):
    response = lf.lambda_handler(intent(name))
    assert speech(response) == "Ok, a presto."
    assert ends_session(response) is True


def test_an_unknown_intent_asks_again():
    response = lf.lambda_handler(intent("AMAZON.FallbackIntent"))
    assert speech(response).startswith("Non ho capito")
    assert ends_session(response) is False


def test_session_ended_gets_an_empty_response():
    response = lf.lambda_handler(alexa_event({"type": "SessionEndedRequest"}))
    assert response == {"version": "1.0", "response": {}}


def test_an_empty_item_asks_again_without_calling_familywall(fw):
    response = lf.lambda_handler(intent("AddItemIntent", item=""))
    assert speech(response).startswith("Non ho capito cosa aggiungere")
    assert ends_session(response) is False
    assert fw.calls == []


def test_adding_items_updates_the_list_and_confirms(fw):
    response = lf.lambda_handler(intent("AddItemIntent", item="latte e pane alla lista della spesa"))
    assert speech(response) == "Ho aggiunto Latte e Pane alla lista Spesa."
    assert ends_session(response) is True
    assert fw.created == [("list-1", "Latte"), ("list-1", "Pane")]


def test_every_request_starts_a_fresh_familywall_session(fw):
    lf.lambda_handler(intent("AddItemIntent", item="latte"))
    lf.lambda_handler(intent("AddItemIntent", item="pane"))
    assert fw.logins == 2


def test_wrong_credentials_are_explained(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    response = lf.lambda_handler(intent("AddItemIntent", item="latte"))
    assert speech(response) == "Non riesco ad accedere a Family Wall. Controlla email e password della skill."
    assert fw.created == []


def test_familywall_down_is_explained(fw):
    fw.http_errors["log2in"] = 502
    response = lf.lambda_handler(intent("AddItemIntent", item="latte"))
    assert speech(response) == "Non sono riuscito ad aggiungere Latte. Riprova tra poco."


def test_a_partial_failure_says_what_was_added(fw):
    fw.reject_texts = {"Pane"}
    response = lf.lambda_handler(intent("AddItemIntent", item="latte, pane e uova"))
    assert speech(response) == "Ho aggiunto solo Latte, poi Family Wall ha dato errore."
    assert fw.created == [("list-1", "Latte")]
