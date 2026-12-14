"""End to end: Alexa event in, spoken answer out, tasks on the fake FamilyWall."""

import pytest

from lambda_function import lambda_handler
from tests.helpers import alexa_event, ends_session, intent, launch, speech


@pytest.fixture(autouse=True)
def _allowed(alexa_allowed):
    pass


def test_launch_asks_what_to_add_and_keeps_listening():
    response = lambda_handler(launch())
    assert speech(response).startswith("Dimmi cosa aggiungere")
    assert ends_session(response) is False


def test_help_explains_and_keeps_listening():
    response = lambda_handler(intent("AMAZON.HelpIntent"))
    assert "aggiungi latte e pane" in speech(response)
    assert "nella categoria frutta" in speech(response)
    assert ends_session(response) is False


@pytest.mark.parametrize("name", [
    "AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent",
])
def test_stop_says_goodbye(name):
    response = lambda_handler(intent(name))
    assert speech(response) == "Ok, a presto."
    assert ends_session(response) is True


def test_an_unknown_intent_asks_again():
    response = lambda_handler(intent("AMAZON.FallbackIntent"))
    assert speech(response).startswith("Non ho capito")
    assert ends_session(response) is False


def test_session_ended_gets_an_empty_response():
    response = lambda_handler(alexa_event({"type": "SessionEndedRequest"}))
    assert response == {"version": "1.0", "response": {}}


def test_an_empty_item_asks_again_without_calling_familywall(fw):
    response = lambda_handler(intent("AddItemIntent", item=""))
    assert speech(response).startswith("Non ho capito cosa aggiungere")
    assert ends_session(response) is False
    assert fw.calls == []


def test_adding_items_updates_the_shopping_list_and_confirms(fw):
    response = lambda_handler(intent("AddItemIntent", item="latte e pane alla lista della spesa"))
    assert speech(response) == "Ho aggiunto Latte e Pane alla lista della spesa."
    assert ends_session(response) is True
    assert fw.created == [("taskList/42_2", "Latte"), ("taskList/42_2", "Pane")]
    assert fw.task_categories == {"Latte": "taskCategory/42_403", "Pane": "taskCategory/42_402"}


def test_a_named_list_is_said_by_name(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "spesa settimanale")
    response = lambda_handler(intent("AddItemIntent", item="latte"))
    assert speech(response) == "Ho aggiunto Latte alla lista Spesa settimanale."


def test_an_existing_category_is_confirmed(fw):
    response = lambda_handler(intent("AddItemIntent", item="burro e panna nella categoria formaggi"))
    assert speech(response) == ("Ho aggiunto Burro e Panna alla lista della spesa, "
                                "nella categoria Latte e Formaggi.")


def test_a_new_category_is_confirmed_as_new(fw):
    response = lambda_handler(intent("AddItemIntent", item="detersivo nella categoria pulizie"))
    assert speech(response) == ("Ho aggiunto Detersivo alla lista della spesa, "
                                "nella nuova categoria Pulizie.")
    assert [c["name"] for c in fw.created_categories] == ["Pulizie"]


def test_every_request_starts_a_fresh_familywall_session(fw):
    lambda_handler(intent("AddItemIntent", item="latte"))
    lambda_handler(intent("AddItemIntent", item="pane"))
    assert fw.logins == 2


def test_wrong_credentials_are_explained(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    response = lambda_handler(intent("AddItemIntent", item="latte"))
    assert speech(response) == "Non riesco ad accedere a Family Wall. Controlla email e password della skill."
    assert fw.created == []


def test_familywall_down_is_explained(fw):
    fw.http_errors["log2in"] = 502
    response = lambda_handler(intent("AddItemIntent", item="latte"))
    assert speech(response) == "Non sono riuscito ad aggiungere Latte. Riprova tra poco."


def test_a_partial_failure_says_what_was_added(fw):
    fw.reject_texts = {"Pane"}
    response = lambda_handler(intent("AddItemIntent", item="latte, pane e uova"))
    assert speech(response) == "Ho aggiunto solo Latte, poi Family Wall ha dato errore."
    assert fw.created == [("taskList/42_2", "Latte")]
