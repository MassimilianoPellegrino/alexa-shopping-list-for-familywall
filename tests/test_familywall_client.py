"""The FamilyWall client against the fake server: login, retries, lists."""

import http.client
import logging
import re
import socket
import ssl
import urllib.parse
from concurrent.futures import wait

import pytest

from app import familywall as client
from app.familywall import TargetList
from tests.fake_familywall import CLIENT_ID, LOGIN

IT = "it_IT"  # most tests here use the Italian catalogue; English ones pass "en_US"

SYSTEM_LIST = "taskList/42_2"


# -- login -----------------------------------------------------------------


def test_login_sends_the_credentials_with_the_web_apps_identification(fw):
    client.login()
    ((_, form, headers),) = fw.calls_to(LOGIN)
    assert (form["identifier"], form["password"]) == (fw.email, fw.password)
    assert headers["authorization"] == CLIENT_ID


def test_every_other_call_sends_the_access_token(fw):
    client.get_lists()
    ((_, _, headers),) = fw.calls_to("taskgettasklists")
    assert [headers["authorization"]] == ["Bearer " + token for token in fw.tokens]


def test_without_the_web_apps_identification_no_credentials_are_sent(fw):
    """It is not a wrong password: Alexa must not say to check it."""
    fw.web_config = "var FizConfig = {};"
    with pytest.raises(client.FamilyWallError, match="no client identification") as caught:
        client.login()
    assert not isinstance(caught.value, client.AuthFailed)
    assert fw.logins == 0


def test_wrong_password_raises_auth_failed(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    with pytest.raises(client.AuthFailed):
        client.login()


def test_a_login_refused_with_http_401_is_a_wrong_password(fw):
    fw.http_errors[LOGIN] = 401
    with pytest.raises(client.AuthFailed, match="HTTP 401"):
        client.login()


def test_missing_credentials_raise_auth_failed_without_calling_familywall(fw, monkeypatch):
    monkeypatch.delenv("FW_PASSWORD")
    with pytest.raises(client.AuthFailed):
        client.login()
    assert fw.calls == []


def test_a_login_without_an_access_token_fails(fw):
    fw.odd_answers[LOGIN] = {}
    with pytest.raises(client.AuthFailed, match="no access token"):
        client.login()


def test_familywall_unreachable_is_not_a_wrong_password(fw, monkeypatch):
    """Alexa must say "try again later", not "check email and password"."""
    with socket.socket() as sock:  # a port nobody listens on once closed
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    monkeypatch.setenv("FW_BASE_URL", "http://127.0.0.1:%d" % port)
    with pytest.raises(client.FamilyWallError, match="network error") as caught:
        client.add_items(["Latte"], IT)
    assert not isinstance(caught.value, client.AuthFailed)


@pytest.mark.parametrize("failure, error", [("http_errors", "HTTP 503"), ("drop_on", "network error")])
def test_the_web_apps_configuration_out_of_reach_is_not_a_wrong_password(fw, failure, error):
    if failure == "http_errors":
        fw.http_errors["fiz_config.js"] = 503
    else:
        fw.drop_on.add("fiz_config.js")
    with pytest.raises(client.FamilyWallError, match=error) as caught:
        client.login()
    assert not isinstance(caught.value, client.AuthFailed)
    assert fw.logins == 0


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "ftp://example.com", "api.familywall.com", "http://localhost:port"]
)
def test_a_base_url_that_is_not_http_is_refused(fw, monkeypatch, url):
    monkeypatch.setenv("FW_BASE_URL", url)
    with pytest.raises(client.FamilyWallError, match="http"):
        client.login()
    assert fw.logins == 0


# -- session expiry and errors ---------------------------------------------


def test_an_expired_session_is_renewed_once(fw):
    fw.expire_next = 1
    assert [lst["metaId"] for lst in client.get_lists()] == ["taskList/42_1", SYSTEM_LIST, "taskList/42_3"]
    assert fw.logins == 2


def test_a_session_refused_inside_the_json_counts_as_expired():
    """FamilyWall has two ways to refuse a session: HTTP 401, and this one."""
    refused = '{"a00": {"un": {"un": {"FiZClassId": "501", "message": "not allowed by ruleset NOAUTHENT"}}}}'
    with pytest.raises(client.SessionExpired, match="NOAUTHENT"):
        client._unwrap(refused, "taskgettasklists")


def test_calls_that_find_the_session_expired_at_the_same_time_log_in_once(fw):
    client.add_items(["Latte"], IT)
    fw.tokens.clear()
    assert client.add_items(["Pane"], IT).added == ["Pane"]
    assert fw.logins == 2


def test_a_login_refused_to_one_call_is_not_tried_again_by_the_others(fw):
    client.add_items(["Latte"], IT)
    fw.tokens.clear()
    fw.password = "changed in the app"
    with pytest.raises(client.AuthFailed):
        client.add_items(["Pane"], IT)
    assert fw.logins == 2
    assert [text for _, text in fw.created] == ["Latte"]


def test_an_html_answer_counts_as_an_expired_session(fw):
    fw.html_next = 1
    assert client.get_lists()
    assert fw.logins == 2


def test_gives_up_when_the_new_session_expires_too(fw):
    fw.expire_next = 5
    with pytest.raises(client.SessionExpired):
        client.get_lists()
    assert fw.logins == 2


def test_an_http_error_is_a_familywall_error(fw):
    fw.http_errors["taskgettasklists"] = 502
    with pytest.raises(client.FamilyWallError, match="HTTP 502"):
        client.get_lists()


@pytest.mark.parametrize(
    "body, error",
    [
        ("not json", "invalid JSON"),
        ('{"something": "else"}', "unexpected response"),
        ('{"a00": {"r": {}}}', "missing result"),
    ],
)
def test_malformed_answers_raise_familywall_error(body, error):
    with pytest.raises(client.FamilyWallError, match=error):
        client._unwrap(body, "taskgettasklists")


# -- the connection --------------------------------------------------------


def test_calls_made_one_after_the_other_share_a_connection(fw):
    client.get_lists()
    client.get_lists()
    assert len(fw.connections) == 3  # the login too
    assert len(set(fw.connections)) == 1


def test_calls_made_at_the_same_time_use_a_connection_each(fw):
    client.add_items(["Latte", "Pane"], IT)
    assert len(fw.connections) == 7  # login, four things to read, two items
    assert len(set(fw.connections)) <= 4


def test_a_compressed_answer_that_arrives_incomplete_is_an_error(fw):
    fw.cut_on.add("taskgettasklists")
    with pytest.raises(client.FamilyWallError, match="network error on taskgettasklists"):
        client.get_lists()


def test_the_connection_to_familywall_is_encrypted_and_checks_the_certificate():
    connection = client._connection(urllib.parse.urlsplit(client.DEFAULT_BASE_URL))
    assert isinstance(connection, http.client.HTTPSConnection)
    assert client._tls.verify_mode == ssl.CERT_REQUIRED
    assert client._tls.check_hostname


def test_a_connection_left_unused_is_replaced(fw, monkeypatch):
    """The server drops it: a Lambda may sleep for hours between two requests."""
    client.get_lists()
    monkeypatch.setattr(client, "MAX_IDLE", -1)
    client.get_lists()
    assert len(set(fw.connections)) == 2
    assert fw.logins == 1


def test_an_item_whose_creation_got_no_answer_is_not_created_twice(fw):
    fw.drop_on.add("taskcreate2")
    with pytest.raises(client.FamilyWallError, match="network error on taskcreate2"):
        client.add_items(["Latte"], IT)
    assert [text for _, text in fw.created] == ["Latte"]


def test_a_lost_connection_does_not_affect_the_next_call(fw):
    fw.drop_on.add("taskgettasklists")
    with pytest.raises(client.FamilyWallError, match="network error"):
        client.get_lists()
    fw.drop_on.clear()
    assert client.get_lists()


def test_what_was_prepared_is_used_by_the_first_request(fw):
    client.prepare()
    assert client._state.idle.qsize() == client.PARALLEL
    assert fw.logins == 0  # no credentials are sent ahead
    assert client.add_items(["Latte"], IT).added == ["Latte"]
    assert len(fw.calls_to("fiz_config.js")) == 1
    assert len(set(fw.connections)) <= client.PARALLEL


def test_what_was_prepared_long_ago_is_not_used(fw, monkeypatch):
    """AWS may start a Lambda well before its first request."""
    client.prepare()
    monkeypatch.setattr(client, "MAX_IDLE", -1)
    client.login()
    assert len(fw.calls_to("fiz_config.js")) == 2


def test_what_could_not_be_prepared_is_asked_for_again(fw):
    fw.http_errors["fiz_config.js"] = 503
    client.prepare()
    assert client._state.prepared
    wait([client._state.prepared[1]])
    fw.http_errors.clear()
    assert client.add_items(["Latte"], IT).added == ["Latte"]


def test_the_log_says_how_long_each_call_took_and_nothing_private(fw, caplog):
    caplog.set_level(logging.INFO)
    client.add_items(["Latte"], IT)
    timed = {line.split(":")[0] for line in caplog.messages if re.fullmatch(r".+: \d+ ms", line)}
    assert timed == {"the web app's configuration"} | {call[0] for call in fw.calls} - {"fiz_config.js"}
    for private in (fw.email, fw.password, CLIENT_ID, *fw.tokens, "Latte"):
        assert private not in caplog.text


# -- choosing the list -----------------------------------------------------


def test_without_configuration_the_built_in_shopping_list_is_used(fw):
    """The built-in shopping list (the one with a systemId) wins, even when another
    shopping list comes first."""
    assert client.resolve_list() == TargetList(SYSTEM_LIST, None, True)


def test_without_a_built_in_list_the_first_shopping_list_is_used(fw):
    fw.lists = [lst for lst in fw.lists if not lst.get("systemId")]
    assert client.resolve_list() == TargetList("taskList/42_1", "Spesa settimanale", True)


def test_the_resolved_list_is_remembered(fw):
    client.resolve_list()
    client.resolve_list()
    assert len(fw.calls_to("taskgettasklists")) == 1


def test_a_list_can_be_chosen_by_name_ignoring_case_and_spaces(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "  LAVORI ")
    assert client.resolve_list() == TargetList("taskList/42_3", "Lavori", False)


def test_an_unknown_list_name_is_an_error(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Vacanze")
    with pytest.raises(client.FamilyWallError, match="not found"):
        client.resolve_list()


@pytest.mark.parametrize("spoken", ["Lavori", "lavoro", "Spesa settimanale", "settimanale"])
def test_a_named_list_is_matched_like_a_category(fw, spoken):
    expected = "Lavori" if spoken.lower().startswith("lavor") else "Spesa settimanale"
    assert client.named_list(spoken).name == expected


def test_a_named_list_wins_over_the_configured_one_for_that_request_only(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Spesa settimanale")
    assert client.add_items(["Latte"], IT, list_name="Lavori").list_name == "Lavori"
    assert client.add_items(["Latte"], IT).list_name == "Spesa settimanale"
    assert fw.created == [("taskList/42_3", "Latte"), ("taskList/42_1", "Latte")]


def test_a_misheard_name_that_fits_several_lists_is_an_error(fw):
    fw.lists += [
        {"metaId": "taskList/42_4", "name": "Casa al mare", "taskListType": "SHOPPING_LIST"},
        {"metaId": "taskList/42_5", "name": "Casa in montagna", "taskListType": "SHOPPING_LIST"},
    ]
    assert client.named_list("casa al mare").id == "taskList/42_4"
    with pytest.raises(client.ListAmbiguous):
        client.named_list("casa")


def test_a_list_created_while_the_lambda_is_warm_is_found(fw):
    client.named_list("Lavori")
    client.named_list("Lavori")
    assert len(fw.calls_to("taskgettasklists")) == 1
    fw.lists.append({"metaId": "taskList/42_4", "name": "Festa", "taskListType": "OTHER"})
    assert client.named_list("Festa").id == "taskList/42_4"


def test_a_list_is_created_for_the_whole_family(fw):
    result = client.add_items(["Candeline"], IT, list_name="Festa", create=True)
    assert (result.list_name, result.list_created, result.added) == ("Festa", True, ["Candeline"])
    form = {"name": "Festa", "taskListType": "SHOPPING_LIST", "sharedToAll": "true"}
    assert [form | sent for sent in fw.created_lists] == fw.created_lists
    assert fw.created == [(fw.lists[-1]["metaId"], "Candeline")]
    assert client.named_list("festa").id == fw.lists[-1]["metaId"]


def test_a_list_that_exists_by_now_is_not_created_twice(fw):
    result = client.add_items(["Latte"], IT, list_name="Lavori", create=True)
    assert (result.list_name, result.list_created) == ("Lavori", False)
    assert fw.created_lists == []


def test_a_list_that_cannot_be_created_is_an_error(fw):
    fw.odd_answers["taskcreatelist"] = {}
    with pytest.raises(client.FamilyWallError):
        client.add_items(["Latte"], IT, list_name="Festa", create=True)
    assert fw.created == []


def test_a_built_in_list_is_not_matched_by_its_internal_name(fw):
    with pytest.raises(client.ListNotFound):
        client.named_list("shoppinglist")


def test_no_shopping_list_is_an_error(fw):
    fw.lists = [lst for lst in fw.lists if lst["taskListType"] != "SHOPPING_LIST"]
    with pytest.raises(client.FamilyWallError, match="no shopping list"):
        client.resolve_list()


# -- adding items ----------------------------------------------------------


def test_items_are_added_one_by_one_to_the_list(fw):
    result = client.add_items(["Detersivo", "Spugne"], IT)
    assert (result.added, result.list_name, result.category) == (["Detersivo", "Spugne"], None, None)
    assert fw.created == [(SYSTEM_LIST, "Detersivo"), (SYSTEM_LIST, "Spugne")]


def test_a_failure_reports_the_items_already_added(fw):
    fw.reject_texts = {"Pane"}
    with pytest.raises(client.FamilyWallError) as caught:
        client.add_items(["Latte", "Pane", "Uova"], IT)
    assert caught.value.added == ["Latte"]
    assert fw.created == [(SYSTEM_LIST, "Latte")]


# -- the category FamilyWall suggests ----------------------------------------


def test_each_item_goes_to_its_suggested_category(fw):
    client.add_items(["Mozzarelle", "pane", "Fior di latte", "Pesce", "Pesci", "Detersivo"], IT)
    assert fw.task_categories == {
        "Mozzarelle": "taskCategory/42_403",  # plural of a suggestion
        "pane": "taskCategory/42_402",  # any case
        "Fior di latte": "taskCategory/42_403",  # an alternate name
        "Pesce": "taskCategory/42_401",  # fish, not peach ("Pesca"), which shares its key
        "Pesci": "",  # could be either: no guess
        "Detersivo": "",  # no suggestion: uncategorized
    }
    ((_, form, _),) = fw.calls_to("taskgettasksuggestionswcat")
    assert (form["tasklistType"], form["locale"]) == ("SHOPPING_LIST", "it_IT")


def test_suggestions_follow_the_locale(fw):
    client.add_items(["Milk", "Latte"], "en_US")
    assert fw.task_categories == {"Milk": "taskCategory/42_304", "Latte": ""}


def test_the_suggestion_catalogue_is_downloaded_once(fw):
    client.add_items(["Latte"], IT)
    client.add_items(["Pane"], IT)
    assert len(fw.calls_to("taskgettasksuggestionswcat")) == 1


def test_without_suggestions_items_are_still_added(fw):
    fw.http_errors["tasksync"] = 502
    fw.http_errors["taskgettasksuggestionswcat"] = 502
    assert client.add_items(["Latte"], IT).added == ["Latte"]
    assert fw.task_categories == {"Latte": ""}


def test_a_list_that_is_not_for_shopping_gets_no_categories(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Lavori")
    result = client.add_items(["Latte"], IT, category="Frutta")
    assert result.category is None
    assert fw.task_categories == {"Latte": ""}
    assert fw.created_categories == []


# -- where the family put an item before ------------------------------------


def test_an_item_goes_where_the_family_put_it_last_time(fw):
    client.add_items(["Candeline", "candelina", "Grissini"], IT)
    assert fw.task_categories == {
        "Candeline": "taskCategory/42_410",  # not in the catalogue
        "candelina": "taskCategory/42_410",  # singular, any case
        "Grissini": "taskCategory/42_404",  # the newest of two
    }


def test_the_familys_habit_beats_the_catalogue(fw):
    client.add_items(["Mela", "Pane"], IT)
    assert fw.task_categories == {"Mela": "taskCategory/42_404", "Pane": "taskCategory/42_402"}


def test_past_items_without_a_usable_category_are_no_hint(fw):
    client.add_items(["Sale", "Impasto pizza", "Cheddar", "Chiamare idraulico"], IT)
    assert fw.task_categories == {
        "Sale": "taskCategory/42_404",  # the newest has no category: the one before counts
        "Impasto pizza": "",  # its category was deleted
        "Cheddar": "",  # an English category, not shown in Italian
        "Chiamare idraulico": "",  # a to-do list's category
    }


def test_past_items_follow_the_locale(fw):
    client.add_items(["Cheddar"], "en_US")
    assert fw.task_categories == {"Cheddar": "taskCategory/42_304"}


def test_an_item_added_by_voice_is_remembered(fw):
    client.add_items(["Sciarpa"], IT, category="Casa")
    client.add_items(["Sciarpe"], IT)
    assert fw.task_categories["Sciarpe"] == "taskCategory/42_410"


def test_only_changes_are_downloaded_after_the_first_time(fw):
    start = fw.version
    client.add_items(["Latte"], IT)
    client.add_items(["Pane"], IT)
    for endpoint in ("tasksync", "taskcategorysync"):
        first, second = (form for _, form, _ in fw.calls_to(endpoint))
        assert "syncToken" not in first
        assert second["syncToken"] == str(start)  # the token the first answer gave


def test_a_deleted_category_stops_being_a_hint(fw):
    client.add_items(["Latte"], IT)
    fw.delete_category("taskCategory/42_410")
    client.add_items(["Candeline"], IT)
    assert fw.task_categories["Candeline"] == ""


def test_a_refused_sync_token_downloads_everything_again(fw):
    client.add_items(["Latte"], IT)
    fw.refuse_sync_tokens = True
    client.add_items(["Candeline"], IT)
    assert fw.task_categories["Candeline"] == "taskCategory/42_410"
    assert "syncToken" not in fw.calls_to("tasksync")[-1][1]


def test_an_unexpected_sync_answer_only_costs_the_hint(fw):
    fw.odd_answers["tasksync"] = []  # a list instead of the sync object
    client.add_items(["Mela"], IT)
    assert fw.task_categories == {"Mela": "taskCategory/42_400"}  # the catalogue's aisle


@pytest.mark.parametrize("endpoint", ["taskcategorysync", "tasksync", "taskgettasksuggestionswcat"])
def test_a_password_changed_meanwhile_stops_at_the_first_refused_login(fw, endpoint):
    """Other errors while looking for a category only cost the category. A refused
    login stops everything at once: no more logins with a wrong password, which
    could get the account locked, and the user hears that the password is wrong."""
    client.resolve_list()  # a session opened with the old password
    fw.password = "changed in the app"
    fw.expire_on.add(endpoint)
    with pytest.raises(client.AuthFailed):
        client.add_items(["Latte"], IT)
    assert fw.logins == 2  # the first one, then a single refused one
    assert fw.created == []


def test_a_refused_login_during_a_sync_of_changes_is_not_retried(fw):
    """A refused sync token makes the client download everything again, but a
    refused login must not: it would only try the wrong password once more."""
    client.add_items(["Latte"], IT)  # from now on, syncs ask only for changes
    fw.password = "changed in the app"
    fw.expire_on.add("tasksync")
    with pytest.raises(client.AuthFailed):
        client.add_items(["Pane"], IT)
    assert fw.logins == 2
    assert fw.created == [(SYSTEM_LIST, "Latte")]


@pytest.mark.parametrize("endpoint", ["tasksync", "taskcategorysync"])
def test_without_past_items_the_catalogue_still_works(fw, endpoint):
    fw.http_errors[endpoint] = 502
    client.add_items(["Candeline", "Mela"], IT)
    assert fw.task_categories == {"Candeline": "", "Mela": "taskCategory/42_400"}


# -- items already in the list ----------------------------------------------


def test_an_item_still_to_buy_is_not_added_again(fw):
    fw.add_open_task(101, "Caffè")
    result = client.add_items(["caffe", "Pane"], IT)
    assert (result.added, result.already_there) == (["Pane"], ["caffe"])
    assert [text for _, text in fw.created] == ["Pane"]


def test_an_item_already_bought_is_added_again(fw):
    result = client.add_items(["Candeline"], IT)  # ticked off in the past
    assert (result.added, result.already_there) == (["Candeline"], [])


def test_an_item_of_another_list_is_still_added(fw):
    fw.add_open_task(101, "Soap", list_id="taskList/42_3")
    assert client.add_items(["Soap"], "en_US").added == ["Soap"]


def test_a_similar_name_is_another_item(fw):
    """Peach and fish differ by the last vowel, like a singular and its plural."""
    fw.add_open_task(101, "Pesca")
    assert client.add_items(["Pesce"], IT).added == ["Pesce"]


def test_no_category_is_created_for_items_already_there(fw):
    fw.add_open_task(101, "Candles")
    result = client.add_items(["Candles"], "en_US", category="gifts")
    assert (result.already_there, result.category) == (["Candles"], None)
    assert fw.created_categories == []


def test_when_the_list_cannot_be_read_items_are_added_anyway(fw):
    fw.add_open_task(101, "Soap")
    fw.http_errors["tasksync"] = 502
    assert client.add_items(["Soap"], "en_US").added == ["Soap"]


# -- moving an item to another category ------------------------------------


def test_a_moved_item_changes_category_and_nothing_else(fw):
    client.add_items(["Soap", "Milk"], "en_US")
    assert client.move_item("soap", "household", "en_US") == ("Soap", "Household")
    ((_, form, _),) = fw.calls_to("taskmove")
    assert set(form) == {"taskId", "taskCategoryId", "partnerScope"}
    assert client.get_open_items() == [("Milk", "Dairy & Eggs"), ("Soap", "Household")]


def test_a_moved_item_goes_there_next_time(fw):
    client.add_items(["Soap"], "en_US", category="Dairy")
    client.move_item("Soap", "household", "en_US")
    fw.tick_off("Soap")
    client.add_items(["Soap"], "en_US")
    assert fw.task_categories["Soap"] == "taskCategory/42_316"


def test_an_item_already_bought_is_not_moved(fw):
    with pytest.raises(client.FamilyWallError, match="no item to buy is called 'Candeline'"):
        client.move_item("Candeline", "Casa", IT)
    assert fw.calls_to("taskmove") == []


def test_moving_never_creates_a_category(fw):
    client.add_items(["Soap"], "en_US")
    with pytest.raises(client.FamilyWallError, match="no category matches 'gifts'"):
        client.move_item("Soap", "gifts", "en_US")
    assert fw.created_categories == []
    assert fw.calls_to("taskmove") == []


# -- the category the user asks for ---------------------------------------


def test_an_existing_category_is_used_for_every_item(fw):
    result = client.add_items(["Burro", "Mozzarella"], IT, category="Formaggi")
    assert (result.category, result.category_created) == ("Latte & Formaggi", False)
    assert fw.task_categories == {"Burro": "taskCategory/42_403", "Mozzarella": "taskCategory/42_403"}
    assert not fw.created_categories
    assert not fw.calls_to("taskgettasksuggestionswcat")


def test_built_in_categories_answer_to_their_synonyms(fw):
    result = client.add_items(["Yogurt"], IT, category="Latticini")
    assert (result.category, result.category_created) == ("Latte & Formaggi", False)


def test_the_familys_own_categories_can_be_chosen(fw):
    assert client.add_items(["Aspirina"], IT, category="Farmacia").category == "Farmaci"


@pytest.mark.parametrize("spoken", ["Vegetables", "Urgenti"])
def test_categories_of_other_languages_or_lists_are_not_candidates(fw, spoken):
    assert client.add_items(["Latte"], IT, category=spoken).category_created


def test_a_new_category_is_created_only_when_nothing_matches(fw):
    result = client.add_items(["Sciarpa"], IT, category="Regali")
    assert (result.category, result.category_created) == ("Regali", True)
    (form,) = fw.created_categories
    assert form == {
        "name": "Regali",
        "emoji": client.NEW_CATEGORY_EMOJI,
        "taskListType": "SHOPPING_LIST",
        "tasklistId": SYSTEM_LIST,
        "locale": "it",
        "partnerScope": "Family",
    }
    assert fw.task_categories["Sciarpa"] == fw.categories[-1]["metaId"]


def test_a_new_category_without_an_id_adds_nothing(fw):
    """Items never go to a category FamilyWall did not confirm."""
    fw.odd_answers["taskcategoryput"] = {}
    with pytest.raises(client.FamilyWallError, match="no category") as caught:
        client.add_items(["Sciarpa"], IT, category="Regali")
    assert caught.value.added == []
    assert fw.created == []


def test_a_refused_category_adds_nothing(fw):
    fw.http_errors["taskcategoryput"] = 500
    with pytest.raises(client.FamilyWallError) as caught:
        client.add_items(["Sciarpa"], IT, category="Regali")
    assert caught.value.added == []
    assert fw.created == []
