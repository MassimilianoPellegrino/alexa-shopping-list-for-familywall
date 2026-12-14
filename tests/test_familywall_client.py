"""The FamilyWall client against the fake server: login, cookies, retries, lists."""

import pytest

from familywall_alexa import familywall as client


def _cookie_names():
    return sorted(c.name for c in client._jar)


# -- login -----------------------------------------------------------------

def test_login_sends_the_credentials_and_no_autologin_token(fw):
    client.login()
    (_, form, _, _), = fw.calls_to("log2in")
    assert form["a00identifier"] == fw.email
    assert form["a00password"] == fw.password
    assert "a00generateAutologinToken" not in form


def test_login_stores_the_session_and_load_balancer_cookies(fw):
    client.login()
    assert _cookie_names() == ["AWSALB", "JSESSIONID"]
    assert client._state.token


def test_wrong_password_raises_auth_failed(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    with pytest.raises(client.AuthFailed):
        client.login()


def test_missing_credentials_raise_auth_failed_without_calling_familywall(fw, monkeypatch):
    monkeypatch.delenv("FW_PASSWORD")
    with pytest.raises(client.AuthFailed):
        client.login()
    assert fw.calls == []


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com", "api.familywall.com"])
def test_a_base_url_that_is_not_http_is_refused(fw, monkeypatch, url):
    monkeypatch.setenv("FW_BASE_URL", url)
    with pytest.raises(client.FamilyWallError, match="http"):
        client.login()
    assert fw.calls == []


# -- the load balancer cookie (regression for the NOAUTHENT bug) ------------

def test_authenticated_calls_send_back_every_cookie(fw):
    client.get_lists()
    (_, _, cookies, headers), = fw.calls_to("taskgettasklists")
    assert set(cookies) == {"JSESSIONID", "AWSALB"}
    assert headers["tokencsrf"] == client._state.token


def test_without_awsalb_the_request_reaches_a_node_without_the_session(fw):
    """The original bug: dropping AWSALB makes FamilyWall answer NOAUTHENT."""
    client.login()
    client._jar.clear(domain="127.0.0.1", path="/", name="AWSALB")
    with pytest.raises(client.SessionExpired, match="NOAUTHENT"):
        client._unwrap(client._post("taskgettasklists", {}), "taskgettasklists")


# -- session expiry and errors ---------------------------------------------

def test_an_expired_session_is_renewed_once(fw):
    fw.expire_next = 1
    assert [lst["metaId"] for lst in client.get_lists()] == ["list-1", "list-2"]
    assert fw.logins == 2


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


@pytest.mark.parametrize("body, error", [
    ("not json", "invalid JSON"),
    ('{"something": "else"}', "unexpected response"),
    ('{"a00": {"r": {}}}', "missing result"),
])
def test_malformed_answers_raise_familywall_error(body, error):
    with pytest.raises(client.FamilyWallError, match=error):
        client._unwrap(body, "taskgettasklists")


# -- choosing the list -----------------------------------------------------

def test_a_configured_list_id_skips_the_lookup(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_ID", "list-9")
    monkeypatch.setenv("FW_LIST_NAME", "Casa")
    assert client.resolve_list() == ("list-9", "Casa")
    assert fw.calls == []


def test_without_configuration_the_first_shopping_list_is_used(fw):
    assert client.resolve_list() == ("list-1", "Spesa")


def test_the_resolved_list_is_remembered(fw):
    client.resolve_list()
    client.resolve_list()
    assert len(fw.calls_to("taskgettasklists")) == 1


def test_a_list_can_be_chosen_by_name_ignoring_case_and_spaces(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "  LAVORI ")
    assert client.resolve_list() == ("list-2", "Lavori")


def test_an_unknown_list_name_is_an_error(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Vacanze")
    with pytest.raises(client.FamilyWallError, match="not found"):
        client.resolve_list()


def test_no_shopping_list_is_an_error(fw):
    fw.lists = [lst for lst in fw.lists if lst["taskListType"] != "SHOPPING_LIST"]
    with pytest.raises(client.FamilyWallError, match="no shopping list"):
        client.resolve_list()


# -- adding items ----------------------------------------------------------

def test_items_are_added_one_by_one_to_the_list(fw):
    added, name = client.add_items(["Latte", "Pane"])
    assert (added, name) == (["Latte", "Pane"], "Spesa")
    assert fw.created == [("list-1", "Latte"), ("list-1", "Pane")]


def test_a_failure_reports_the_items_already_added(fw):
    fw.reject_texts = {"Pane"}
    with pytest.raises(client.FamilyWallError) as caught:
        client.add_items(["Latte", "Pane", "Uova"])
    assert caught.value.added == ["Latte"]
    assert fw.created == [("list-1", "Latte")]
