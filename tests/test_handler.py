"""End to end: Alexa event in, spoken answer out, tasks on the fake FamilyWall."""

import importlib

import pytest

import lambda_function
from app import familywall
from lambda_function import lambda_handler
from tests.fake_familywall import LOGIN
from tests.helpers import alexa_event, ends_session, intent, launch, speech

IT = "it-IT"  # the locale of the Italian tests, after the English ones


@pytest.fixture(autouse=True)
def _allowed(alexa_allowed):
    pass


# -- English ---------------------------------------------------------------


def test_english_launch_and_help():
    assert speech(lambda_handler(launch(locale="en-US"))).startswith("Tell me what to add")
    response = lambda_handler(intent("AMAZON.HelpIntent", locale="en-GB"))
    assert "add apples to the fruit category" in speech(response)
    assert ends_session(response) is False


def test_english_adding_items_uses_english_suggestions(fw):
    response = lambda_handler(
        intent("AddItemIntent", item="milk and soap to my shopping list", locale="en-US")
    )
    assert speech(response) == "I added Milk and Soap to the Family Wall shopping list."
    assert fw.task_categories == {"Milk": "taskCategory/42_304", "Soap": ""}
    ((_, form, _),) = fw.calls_to("taskgettasksuggestionswcat")
    assert form["locale"] == "en_US"


def test_english_existing_category(fw):
    response = lambda_handler(intent("AddItemIntent", item="yogurt to the dairy category", locale="en-GB"))
    assert speech(response) == (
        "I added Yogurt to the Family Wall shopping list, in the Dairy and Eggs category."
    )


def test_english_categories_are_english_ones(fw):
    """ "Frutta & Verdura" is Italian: an English "vegetables" must not land there."""
    response = lambda_handler(
        intent("AddItemIntent", item="carrots to the vegetables category", locale="en-US")
    )
    assert speech(response).endswith("in the Fruits and Vegetables category.")


def test_english_new_category(fw):
    response = lambda_handler(intent("AddItemIntent", item="candles to the gifts category", locale="en-US"))
    assert speech(response) == (
        "I added Candles to the Family Wall shopping list, in the new Gifts category."
    )
    (form,) = fw.created_categories
    assert form["locale"] == "en"


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        ("eggs", "You already have Eggs on the Family Wall shopping list."),
        ("milk and eggs", "You already have Milk and Eggs on the Family Wall shopping list."),
        (
            "bread and milk",
            "I added Bread to the Family Wall shopping list. You already had Milk on the list.",
        ),
    ],
)
def test_english_items_already_in_the_list(fw, said, reply):
    fw.add_open_task(101, "Milk")
    fw.add_open_task(102, "Eggs")
    assert speech(lambda_handler(intent("AddItemIntent", item=said, locale="en-US"))) == reply


def test_english_errors(fw, monkeypatch):
    fw.reject_texts = {"Bread"}
    response = lambda_handler(intent("AddItemIntent", item="milk, bread and eggs", locale="en-US"))
    assert speech(response) == "I only added Milk, then Family Wall returned an error."


def test_english_unauthorized(monkeypatch):
    monkeypatch.setenv("ALEXA_USER_IDS", "amzn1.ask.account.someone-else")
    assert speech(lambda_handler(launch(locale="en-US"))) == "This skill is not authorized."


# -- Italian ---------------------------------------------------------------


def test_launch_asks_what_to_add_and_keeps_listening():
    response = lambda_handler(launch(locale=IT))
    assert speech(response).startswith("Dimmi cosa aggiungere")
    assert ends_session(response) is False


def test_help_explains_and_keeps_listening():
    response = lambda_handler(intent("AMAZON.HelpIntent", locale=IT))
    assert "aggiungi latte e pane" in speech(response)
    assert "nella categoria frutta" in speech(response)
    assert ends_session(response) is False


@pytest.mark.parametrize(
    "name",
    [
        "AMAZON.StopIntent",
        "AMAZON.CancelIntent",
        "AMAZON.NavigateHomeIntent",
        "AMAZON.NoIntent",
    ],
)
def test_stop_says_goodbye(name):
    response = lambda_handler(intent(name, locale=IT))
    assert speech(response) == "Ok, a presto."
    assert ends_session(response) is True


def test_an_unknown_intent_asks_again():
    response = lambda_handler(intent("AMAZON.FallbackIntent", locale=IT))
    assert speech(response).startswith("Non ho capito")
    assert ends_session(response) is False


def test_session_ended_gets_an_empty_response():
    response = lambda_handler(alexa_event({"type": "SessionEndedRequest"}))
    assert response == {"version": "1.0", "response": {}}


def test_an_empty_item_asks_again_without_calling_familywall(fw):
    response = lambda_handler(intent("AddItemIntent", item="", locale=IT))
    assert speech(response).startswith("Non ho capito cosa aggiungere")
    assert ends_session(response) is False
    assert fw.calls == []


def test_adding_items_updates_the_shopping_list_and_confirms(fw):
    response = lambda_handler(intent("AddItemIntent", item="latte e pane alla lista della spesa", locale=IT))
    assert speech(response) == "Ho aggiunto Latte e Pane alla lista della spesa di Family Wall."
    assert ends_session(response) is True
    assert fw.created == [("taskList/42_2", "Latte"), ("taskList/42_2", "Pane")]
    assert fw.task_categories == {"Latte": "taskCategory/42_403", "Pane": "taskCategory/42_402"}


def test_a_named_list_is_said_by_name(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "spesa settimanale")
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert speech(response) == "Ho aggiunto Latte alla lista Spesa settimanale di Family Wall."


@pytest.mark.parametrize(
    "locale, name, reply",
    [
        ("en-US", "Party", "I can't find the Party list on Family Wall."),
        ("en-US", "lavori", "There is more than one lavori list on Family Wall."),
        (IT, "Festa", "Non trovo la lista Festa su Family Wall."),
        (IT, "Lavori", "Su Family Wall ci sono più liste che si chiamano Lavori."),
    ],
)
def test_nothing_is_added_when_the_named_list_is_not_certain(fw, monkeypatch, locale, name, reply):
    fw.lists.append({"metaId": "taskList/42_4", "name": "Lavori", "taskListType": "SHOPPING_LIST"})
    monkeypatch.setenv("FW_LIST_NAME", name)
    response = lambda_handler(intent("AddItemIntent", item="milk", locale=locale))
    assert speech(response) == reply
    assert ends_session(response)
    assert fw.created == []


@pytest.mark.parametrize(
    "locale, reply",
    [
        ("en-US", "I can't find a shopping list on Family Wall."),
        (IT, "Non trovo una lista della spesa su Family Wall."),
    ],
)
def test_a_family_without_a_shopping_list_is_told(fw, locale, reply):
    fw.lists = [lst for lst in fw.lists if lst["taskListType"] != "SHOPPING_LIST"]
    assert speech(lambda_handler(intent("AddItemIntent", item="milk", locale=locale))) == reply


@pytest.mark.parametrize(
    "locale, said, new, reply",
    [
        ("en-US", "milk to the lavori list", True, "I added Milk to the Lavori list on Family Wall."),
        (IT, "latte alla lista lavori", True, "Ho aggiunto Latte alla lista Lavori di Family Wall."),
        (IT, "latte alla lista lavori", False, "Ho aggiunto Latte alla lista Lavori. Vuoi aggiungere altro?"),
    ],
)
def test_the_list_can_be_named_in_the_sentence(fw, locale, said, new, reply):
    assert speech(lambda_handler(intent("AddItemIntent", item=said, new=new, locale=locale))) == reply
    assert [list_id for list_id, _ in fw.created] == ["taskList/42_3"]


def test_a_list_and_a_category_can_be_named_together(fw):
    said = "burro alla lista settimanale nella categoria formaggi"
    assert speech(lambda_handler(intent("AddItemIntent", item=said, locale=IT))) == (
        "Ho aggiunto Burro alla lista Spesa settimanale di Family Wall, nella categoria Latte e Formaggi."
    )


def _name_an_unknown_list(said="candeline alla lista festa", locale=IT, new=True):
    return lambda_handler(intent("AddItemIntent", item=said, locale=locale, new=new))


@pytest.mark.parametrize(
    "locale, said, question, reply",
    [
        (
            "en-US",
            "candles to the party list",
            "I can't find the Party list on Family Wall. Do you want me to create it?",
            "I added Candles to the new Party list on Family Wall.",
        ),
        (
            IT,
            "candeline alla lista festa",
            "Non trovo la lista Festa su Family Wall. Vuoi che la crei?",
            "Ho aggiunto Candeline alla nuova lista Festa di Family Wall.",
        ),
        (
            IT,
            "burro nella categoria formaggi alla lista festa",
            "Non trovo la lista Festa su Family Wall. Vuoi che la crei?",
            "Ho aggiunto Burro alla nuova lista Festa di Family Wall, nella categoria Latte e Formaggi.",
        ),
    ],
)
def test_an_unknown_list_is_created_on_a_yes(fw, locale, said, question, reply):
    asked = _name_an_unknown_list(said, locale)
    assert (speech(asked), ends_session(asked)) == (question, False)
    assert (fw.created_lists, fw.created) == ([], [])
    done = lambda_handler(intent("AMAZON.YesIntent", locale=locale, after=asked))
    assert (speech(done), ends_session(done)) == (reply, True)
    assert [list_id for list_id, _ in fw.created] == [fw.lists[-1]["metaId"]]
    assert "sessionAttributes" not in done


def test_an_unknown_list_is_not_created_on_a_no(fw):
    asked = _name_an_unknown_list()
    response = lambda_handler(intent("AMAZON.NoIntent", locale=IT, after=asked))
    assert (speech(response), ends_session(response)) == ("Ok, non ho aggiunto niente.", True)
    assert (fw.created_lists, fw.created) == ([], [])


def test_in_a_conversation_the_skill_asks_for_more_after_the_answer(fw):
    asked = _name_an_unknown_list(new=False)
    no = lambda_handler(intent("AMAZON.NoIntent", locale=IT, after=asked))
    assert (speech(no), ends_session(no)) == ("Ok, non ho aggiunto niente. Vuoi aggiungere altro?", False)
    yes = lambda_handler(intent("AMAZON.YesIntent", locale=IT, after=asked))
    assert speech(yes) == "Ho aggiunto Candeline alla nuova lista Festa. Vuoi aggiungere altro?"
    more = lambda_handler(intent("AMAZON.YesIntent", locale=IT, after=yes))
    assert speech(more) == "Cosa vuoi aggiungere?"
    assert len(fw.created_lists) == 1


def test_an_unclear_answer_repeats_the_question(fw):
    asked = _name_an_unknown_list()
    again = lambda_handler(intent("AMAZON.FallbackIntent", locale=IT, after=asked))
    assert again == asked
    assert fw.created_lists == []


def test_another_request_instead_of_an_answer_drops_the_first(fw):
    asked = _name_an_unknown_list()
    response = lambda_handler(intent("AddItemIntent", item="pane", locale=IT, after=asked))
    assert speech(response) == "Ho aggiunto Pane alla lista della spesa. Vuoi aggiungere altro?"
    assert "sessionAttributes" not in response
    assert fw.created_lists == []


def test_stop_instead_of_an_answer_ends(fw):
    response = lambda_handler(intent("AMAZON.StopIntent", locale=IT, after=_name_an_unknown_list()))
    assert (speech(response), ends_session(response)) == ("Ok, a presto.", True)
    assert fw.created_lists == []


def test_a_list_that_cannot_be_created_is_reported(fw):
    asked = _name_an_unknown_list()
    fw.http_errors["taskcreatelist"] = 500
    response = lambda_handler(intent("AMAZON.YesIntent", locale=IT, after=asked))
    assert speech(response) == "Non sono riuscito ad aggiungere Candeline. Riprova tra poco."


def test_the_configured_list_is_never_offered_for_creation(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Vacanze")
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert (speech(response), ends_session(response)) == ("Non trovo la lista Vacanze su Family Wall.", True)


def test_an_existing_category_is_confirmed(fw):
    response = lambda_handler(
        intent("AddItemIntent", item="burro e panna nella categoria formaggi", locale=IT)
    )
    assert speech(response) == (
        "Ho aggiunto Burro e Panna alla lista della spesa di Family Wall, nella categoria Latte e Formaggi."
    )


def test_a_new_category_is_confirmed_as_new(fw):
    response = lambda_handler(intent("AddItemIntent", item="candele nella categoria regali", locale=IT))
    assert speech(response) == (
        "Ho aggiunto Candele alla lista della spesa di Family Wall, nella nuova categoria Regali."
    )
    assert [c["name"] for c in fw.created_categories] == ["Regali"]


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        ("latte", "Latte è già nella lista della spesa di Family Wall."),
        ("latte e uova", "Latte e Uova sono già nella lista della spesa di Family Wall."),
        (
            "pane e latte",
            "Ho aggiunto Pane alla lista della spesa di Family Wall. Latte era già nella lista.",
        ),
        (
            "pane, latte e uova",
            "Ho aggiunto Pane alla lista della spesa di Family Wall. Latte e Uova erano già nella lista.",
        ),
        (
            "sapone e latte nella categoria casa",
            "Ho aggiunto Sapone alla lista della spesa di Family Wall, nella categoria Casa. "
            "Latte era già nella lista.",
        ),
    ],
)
def test_items_already_in_the_list_are_named(fw, said, reply):
    fw.add_open_task(101, "Latte")
    fw.add_open_task(102, "Uova")
    assert speech(lambda_handler(intent("AddItemIntent", item=said, locale=IT))) == reply


def test_an_item_already_in_a_named_list(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Spesa settimanale")
    fw.add_open_task(101, "Latte", list_id="taskList/42_1")
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert speech(response) == "Latte è già nella lista Spesa settimanale di Family Wall."


@pytest.mark.parametrize("on_aws, prepared", [("alexa-shopping-list-for-familywall", True), ("", False)])
def test_only_a_lambda_that_is_starting_prepares(fw, monkeypatch, on_aws, prepared):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", on_aws)
    importlib.reload(lambda_function)
    assert bool(familywall._state.prepared) == prepared


def test_requests_close_together_share_a_familywall_session(fw):
    lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    lambda_handler(intent("AddItemIntent", item="pane", locale=IT))
    assert fw.logins == 1


def test_a_session_that_expired_between_two_requests_goes_unnoticed(fw):
    lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    fw.tokens.clear()
    response = lambda_handler(intent("AddItemIntent", item="pane", locale=IT))
    assert speech(response) == "Ho aggiunto Pane alla lista della spesa di Family Wall."


def test_after_a_refused_login_the_next_request_tries_again(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    monkeypatch.setenv("FW_PASSWORD", fw.password)
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert speech(response) == "Ho aggiunto Latte alla lista della spesa di Family Wall."


def test_wrong_credentials_are_explained(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert speech(response) == "Non riesco ad accedere a Family Wall. Controlla email e password della skill."
    assert fw.created == []


def test_familywall_down_is_explained(fw):
    fw.http_errors[LOGIN] = 502
    response = lambda_handler(intent("AddItemIntent", item="latte", locale=IT))
    assert speech(response) == "Non sono riuscito ad aggiungere Latte. Riprova tra poco."


def test_a_partial_failure_says_what_was_added(fw):
    fw.reject_texts = {"Pane"}
    response = lambda_handler(intent("AddItemIntent", item="latte, pane e uova", locale=IT))
    assert speech(response) == "Ho aggiunto solo Latte, poi Family Wall ha dato errore."
    assert fw.created == [("taskList/42_2", "Latte")]


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        (
            "pane e latte",
            "Non sono riuscito ad aggiungere Pane. Riprova tra poco. Latte era già nella lista.",
        ),
        (
            "sapone, pane e latte",
            "Ho aggiunto solo Sapone, poi Family Wall ha dato errore. Latte era già nella lista.",
        ),
    ],
)
def test_a_failure_does_not_blame_items_already_in_the_list(fw, said, reply):
    fw.add_open_task(101, "Latte")
    fw.reject_texts = {"Pane"}
    assert speech(lambda_handler(intent("AddItemIntent", item=said, locale=IT))) == reply


def test_when_the_category_fails_items_already_in_the_list_are_still_told_apart(fw):
    fw.add_open_task(101, "Milk")
    fw.http_errors["taskcategorysync"] = 502
    response = lambda_handler(
        intent("AddItemIntent", item="bread and milk to the dairy category", locale="en-US")
    )
    assert speech(response) == (
        "I couldn't add Bread. Please try again in a moment. You already had Milk on the list."
    )


# -- a conversation opened with "open family wall" ----------------------------


def _reprompt(response):
    return response["response"]["reprompt"]["outputSpeech"]["text"]


def test_in_a_conversation_the_skill_asks_for_more(fw):
    response = lambda_handler(intent("AddItemIntent", item="latte", new=False, locale=IT))
    assert speech(response) == "Ho aggiunto Latte alla lista della spesa. Vuoi aggiungere altro?"
    assert ends_session(response) is False
    assert _reprompt(response).startswith("Vuoi aggiungere altro?")


def test_in_a_conversation_family_wall_is_not_named_again(fw):
    fw.add_open_task(101, "Latte")
    response = lambda_handler(intent("AddItemIntent", item="latte", new=False, locale=IT))
    assert speech(response) == "Latte è già nella lista della spesa. Vuoi aggiungere altro?"


def test_in_a_conversation_a_category_is_confirmed_before_asking(fw):
    response = lambda_handler(
        intent("AddItemIntent", item="burro nella categoria formaggi", new=False, locale=IT)
    )
    assert speech(response) == (
        "Ho aggiunto Burro alla lista della spesa, nella categoria Latte e Formaggi. Vuoi aggiungere altro?"
    )
    assert ends_session(response) is False


def test_a_conversation_goes_on_until_the_user_says_no(fw):
    lambda_handler(launch(locale=IT))
    lambda_handler(intent("AddItemIntent", item="latte", new=False, locale=IT))
    lambda_handler(intent("AddItemIntent", item="pane", new=False, locale=IT))
    response = lambda_handler(intent("AMAZON.NoIntent", new=False, locale=IT))
    assert (speech(response), ends_session(response)) == ("Ok, a presto.", True)
    assert [text for _, text in fw.created] == ["Latte", "Pane"]


def test_yes_to_anything_else_asks_what(fw):
    response = lambda_handler(intent("AMAZON.YesIntent", new=False, locale=IT))
    assert (speech(response), ends_session(response)) == ("Cosa vuoi aggiungere?", False)


def test_an_error_ends_the_conversation(fw):
    fw.http_errors[LOGIN] = 502
    response = lambda_handler(intent("AddItemIntent", item="latte", new=False, locale=IT))
    assert speech(response) == "Non sono riuscito ad aggiungere Latte. Riprova tra poco."
    assert ends_session(response) is True


def test_english_conversation(fw):
    response = lambda_handler(intent("AddItemIntent", item="milk", locale="en-US", new=False))
    assert speech(response) == "I added Milk to the shopping list. Anything else?"
    assert _reprompt(response) == "Anything else to add? Say for example: add bread. Or: stop."
