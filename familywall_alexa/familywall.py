"""Client for FamilyWall's private web API.

WARNING: FamilyWall has no public API. This uses the web app's private calls
(protocol reverse-engineered by the community, see
github.com/ryanhunt/familywall-api). It may stop working at any time if
FamilyWall changes something.

Protocol in short: form-encoded POST to <base>/api/<call>. The answer is JSON
wrapped in "a00": the result in a00.r.r, errors in a00.un or a00.ex. HTTP 200
is not enough to mean success. Login returns a CSRF token that authenticated
calls send back in the "tokencsrf" header, together with the session cookies.
"""

import http.cookiejar
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from familywall_alexa.config import env

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.familywall.com"
TIMEOUT = 3  # seconds per call; Alexa allows about 8 seconds in total
DEFAULT_LIST_NAME = "della spesa"  # spoken by Alexa ("alla lista della spesa"), hence Italian


class FamilyWallError(Exception):
    """FamilyWall refused a call or could not be reached.

    add_items() fills `added` with the items created before the failure.
    """

    def __init__(self, *args: object) -> None:
        super().__init__(*args)
        self.added: list[str] = []


class SessionExpired(FamilyWallError):
    """Missing or expired session: logging in again may fix it."""


class AuthFailed(FamilyWallError):
    """Missing or wrong credentials."""


@dataclass
class _State:
    token: str | None = None                 # CSRF token of the current session
    target_list: tuple[str, str] | None = None  # (metaId, name) of the list to add to


# A "warm" Lambda reuses module state across invocations. The Alexa handler
# starts a fresh session on every request but keeps the resolved list.
_state = _State()

# All FamilyWall session cookies, not just JSESSIONID: the server sits behind
# an AWS load balancer that uses AWSALB/AWSALBCORS to route every request to
# the same node as the login. Without these cookies a request may land on
# another node, which doesn't know the session and answers
# "not allowed by ruleset NOAUTHENT".
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


def reset_session() -> None:
    """Forget the session: cookies and CSRF token."""
    _jar.clear()
    _state.token = None


def reset() -> None:
    """Forget everything, the resolved list included."""
    reset_session()
    _state.target_list = None


def _has_cookie(name: str) -> bool:
    return any(c.name == name for c in _jar)


def _base_url() -> str:
    url = env("FW_BASE_URL").strip() or DEFAULT_BASE_URL
    if not url.startswith(("https://", "http://")):
        raise FamilyWallError("FW_BASE_URL must be an http(s) URL")
    return url.rstrip("/")


def _post(endpoint: str, fields: dict[str, str], authed: bool = True) -> str:
    """Form-encoded POST. Returns the response body.

    Cookies (JSESSIONID, AWSALB, ...) are kept and sent back by _opener through _jar.
    """
    form = dict(fields)
    form["partnerScope"] = "Family"
    headers = {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent": "FamilyWallAlexa/1.0",
    }
    if authed:
        if not _state.token or not _has_cookie("JSESSIONID"):
            raise SessionExpired("no session")
        headers["tokencsrf"] = _state.token
    # The scheme is checked by _base_url() and the endpoint is a fixed name.
    req = urllib.request.Request(  # noqa: S310
        "%s/api/%s" % (_base_url(), endpoint),
        data=urllib.parse.urlencode(form).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with _opener.open(req, timeout=TIMEOUT) as resp:
            body: str = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        log.error("HTTP STATUS: %s", exc.code)
        log.error("HTTP BODY: %s", body[:3000])
        raise FamilyWallError("HTTP %s on %s: %s" % (exc.code, endpoint, body[:1000])) from exc
    except OSError as exc:
        raise FamilyWallError("network error on %s: %s" % (endpoint, exc)) from exc
    return body


def _unwrap(body: str, endpoint: str) -> Any:
    """Extract a00.r.r, or raise the error FamilyWall put inside the JSON."""
    if body.lstrip().startswith("<"):
        raise SessionExpired("HTML response on %s" % endpoint)
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise FamilyWallError("invalid JSON on %s" % endpoint) from exc
    a00 = data.get("a00") if isinstance(data, dict) else None
    if not isinstance(a00, dict):
        raise FamilyWallError("unexpected response on %s" % endpoint)

    for kind in ("un", "ex"):
        if kind in a00:
            inner = a00[kind]
            if isinstance(inner, dict) and isinstance(inner.get(kind), dict):
                inner = inner[kind]
            msg = inner.get("message", "") if isinstance(inner, dict) else str(inner)
            code = str(inner.get("FiZClassId", "")) if isinstance(inner, dict) else ""
            # 501 = missing/expired session (or missing CSRF token)
            if kind == "un" and code == "501":
                raise SessionExpired(msg)
            raise FamilyWallError("%s rejected (%s/%s): %s" % (endpoint, kind, code, msg))

    r = a00.get("r")
    if not isinstance(r, dict) or "r" not in r:
        raise FamilyWallError("missing result on %s" % endpoint)
    return r["r"]


def login() -> None:
    """Start a new session with FW_EMAIL and FW_PASSWORD."""
    email, password = env("FW_EMAIL"), env("FW_PASSWORD")
    if not email or not password:
        raise AuthFailed("FW_EMAIL / FW_PASSWORD not set")
    # Start from scratch: new session and load balancer cookies.
    reset_session()
    # No "a00generateAutologinToken": it would ask FamilyWall for a new
    # long-lived "remember me" credential on every login, which we never use.
    body = _post(
        "log2in",
        {
            "transactional": "true",
            "a00identifier": email,
            "a00password": password,
            "a01call": "log2get",
        },
        authed=False,
    )
    try:
        result = _unwrap(body, "log2in")
    except FamilyWallError as exc:
        raise AuthFailed(str(exc)) from exc

    token = result.get("tokenCsrf") if isinstance(result, dict) else None
    if not token or not _has_cookie("JSESSIONID"):
        raise AuthFailed("login returned no token or JSESSIONID")
    if not _has_cookie("AWSALB"):
        log.warning("login returned no AWSALB cookie: load balancer stickiness may not work")
    _state.token = str(token)


def _call(endpoint: str, fields: dict[str, str] | None = None) -> Any:
    """Authenticated call. Logs in if needed, and once more if the session expired."""
    if not _state.token:
        login()
    try:
        return _unwrap(_post(endpoint, fields or {}), endpoint)
    except SessionExpired:
        log.info("FamilyWall session expired on %s: logging in again", endpoint)
        login()
    return _unwrap(_post(endpoint, fields or {}), endpoint)


def get_lists() -> list[dict[str, Any]]:
    result = _call("taskgettasklists")
    return result if isinstance(result, list) else []


def resolve_list() -> tuple[str, str]:
    """Return (metaId, name) of the list to add to.

    FW_LIST_ID skips the lookup. Otherwise the list named FW_LIST_NAME, or
    the first list of type SHOPPING_LIST.
    """
    if _state.target_list:
        return _state.target_list

    configured_id = env("FW_LIST_ID").strip()
    if configured_id:
        _state.target_list = (configured_id, env("FW_LIST_NAME", DEFAULT_LIST_NAME))
        return _state.target_list

    lists = get_lists()
    wanted = env("FW_LIST_NAME").strip().lower()
    if wanted:
        chosen = next((lst for lst in lists if str(lst.get("name", "")).strip().lower() == wanted), None)
        if not chosen:
            raise FamilyWallError("list '%s' not found" % wanted)
    else:
        chosen = next((lst for lst in lists if lst.get("taskListType") == "SHOPPING_LIST"), None)
        if not chosen:
            raise FamilyWallError("no shopping list found")

    _state.target_list = (str(chosen["metaId"]), str(chosen.get("name", DEFAULT_LIST_NAME)))
    return _state.target_list


def add_items(items: list[str]) -> tuple[list[str], str]:
    """Add the items one by one. Return (added, list_name).

    If one fails, the exception carries the ones already added (exc.added).
    """
    list_id, list_name = resolve_list()
    added: list[str] = []
    for text in items:
        try:
            # Same fields as the web app's quick-add (checked on a real account)
            _call("taskcreate2", {
                "taskListId": list_id,
                "text": text,
                "taskCategoryId": "",
                "dueDate": "$empty",
                "picture": "$empty",
                "assignee": "$empty",
            })
        except FamilyWallError as exc:
            exc.added = added
            raise
        added.append(text)
    return added, list_name
