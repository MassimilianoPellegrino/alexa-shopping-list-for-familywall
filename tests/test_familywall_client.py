"""The FamilyWall client against the fake server: login, cookies, retries, lists."""

import pytest

import lambda_function as lf


def _cookie_names():
    return sorted(c.name for c in lf._jar)


# -- login -----------------------------------------------------------------

def test_login_sends_the_credentials_and_no_autologin_token(fw):
    lf._login()
    (_, form, _, _), = fw.calls_to("log2in")
    assert form["a00identifier"] == fw.email
    assert form["a00password"] == fw.password
    assert "a00generateAutologinToken" not in form


def test_login_stores_the_session_and_load_balancer_cookies(fw):
    lf._login()
    assert _cookie_names() == ["AWSALB", "JSESSIONID"]
    assert lf._state["token"]


def test_wrong_password_raises_auth_failed(fw, monkeypatch):
    monkeypatch.setenv("FW_PASSWORD", "wrong")
    with pytest.raises(lf.AuthFailed):
        lf._login()


def test_missing_credentials_raise_auth_failed_without_calling_familywall(fw, monkeypatch):
    monkeypatch.delenv("FW_PASSWORD")
    with pytest.raises(lf.AuthFailed):
        lf._login()
    assert fw.calls == []


# -- the load balancer cookie (regression for the NOAUTHENT bug) ------------

def test_authenticated_calls_send_back_every_cookie(fw):
    lf.get_lists()
    (_, _, cookies, headers), = fw.calls_to("taskgettasklists")
    assert set(cookies) == {"JSESSIONID", "AWSALB"}
    assert headers["tokencsrf"] == lf._state["token"]


def test_without_awsalb_the_request_reaches_a_node_without_the_session(fw):
    """The original bug: dropping AWSALB makes FamilyWall answer NOAUTHENT."""
    lf._login()
    lf._jar.clear(domain="127.0.0.1", path="/", name="AWSALB")
    with pytest.raises(lf.SessionExpired, match="NOAUTHENT"):
        lf._unwrap(lf._post("taskgettasklists", {}), "taskgettasklists")


# -- session expiry and errors ---------------------------------------------

def test_an_expired_session_is_renewed_once(fw):
    fw.expire_next = 1
    assert [lst["metaId"] for lst in lf.get_lists()] == ["list-1", "list-2"]
    assert fw.logins == 2


def test_an_html_answer_counts_as_an_expired_session(fw):
    fw.html_next = 1
    assert lf.get_lists()
    assert fw.logins == 2


def test_gives_up_when_the_new_session_expires_too(fw):
    fw.expire_next = 5
    with pytest.raises(lf.SessionExpired):
        lf.get_lists()
    assert fw.logins == 2


def test_an_http_error_is_a_familywall_error(fw):
    fw.http_errors["taskgettasklists"] = 502
    with pytest.raises(lf.FamilyWallError, match="HTTP 502"):
        lf.get_lists()


@pytest.mark.parametrize("body, error", [
    ("not json", "invalid JSON"),
    ('{"something": "else"}', "unexpected response"),
    ('{"a00": {"r": {}}}', "missing result"),
])
def test_malformed_answers_raise_familywall_error(body, error):
    with pytest.raises(lf.FamilyWallError, match=error):
        lf._unwrap(body, "taskgettasklists")


# -- choosing the list -----------------------------------------------------

def test_a_configured_list_id_skips_the_lookup(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_ID", "list-9")
    monkeypatch.setenv("FW_LIST_NAME", "Casa")
    assert lf.resolve_list() == ("list-9", "Casa")
    assert fw.calls == []


def test_without_configuration_the_first_shopping_list_is_used(fw):
    assert lf.resolve_list() == ("list-1", "Spesa")


def test_a_list_can_be_chosen_by_name_ignoring_case_and_spaces(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "  LAVORI ")
    assert lf.resolve_list() == ("list-2", "Lavori")


def test_an_unknown_list_name_is_an_error(fw, monkeypatch):
    monkeypatch.setenv("FW_LIST_NAME", "Vacanze")
    with pytest.raises(lf.FamilyWallError, match="not found"):
        lf.resolve_list()


def test_no_shopping_list_is_an_error(fw):
    fw.lists = [lst for lst in fw.lists if lst["taskListType"] != "SHOPPING_LIST"]
    with pytest.raises(lf.FamilyWallError, match="no shopping list"):
        lf.resolve_list()


# -- adding items ----------------------------------------------------------

def test_items_are_added_one_by_one_to_the_list(fw):
    added, name = lf.add_items(["Latte", "Pane"])
    assert (added, name) == (["Latte", "Pane"], "Spesa")
    assert fw.created == [("list-1", "Latte"), ("list-1", "Pane")]


def test_a_failure_reports_the_items_already_added(fw):
    fw.reject_texts = {"Pane"}
    with pytest.raises(lf.FamilyWallError) as caught:
        lf.add_items(["Latte", "Pane", "Uova"])
    assert caught.value.added == ["Latte"]
    assert fw.created == [("list-1", "Latte")]
