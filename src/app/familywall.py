"""Client for FamilyWall's private web API.

WARNING: FamilyWall has no public API. This uses the web app's private calls
(protocol reverse-engineered by the community, see
github.com/ryanhunt/familywall-api). It may stop working at any time if
FamilyWall changes something.

Protocol in short: form-encoded POST to <base>/api/<call>. The answer is JSON
wrapped in "a00": the result in a00.r.r, errors in a00.un or a00.ex. HTTP 200
is not enough to mean success. Login needs the web app's public client
identification and returns an access token, which every other call sends in the
"Authorization" header.
"""

import gzip
import http.client
import json
import logging
import queue
import re
import ssl
import threading
import time
import urllib.parse
import zlib
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any

from app import categories
from app.categories import Category
from app.config import env
from app.synonyms import SYNONYMS

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.familywall.com"
WEB_CONFIG_URL = "https://www.familywall.com/config/fiz_config.js"
CLIENT_NAME = "alexa-shopping-list-for-familywall"
USER_AGENT = CLIENT_NAME + "/1.0"
LOGIN = "log2generateaccesstokenbypassword"
TIMEOUT = 3  # seconds per call; Alexa allows about 8 seconds in total
PARALLEL = 3  # calls made at the same time, each on its own connection
MAX_IDLE = 5  # seconds a connection may stay unused before a new one replaces it
SHOPPING_LIST = "SHOPPING_LIST"
NEW_CATEGORY_EMOJI = "\U0001f3f7\ufe0f"  # label, the app's default for a new category


class FamilyWallError(Exception):
    """FamilyWall refused a call or could not be reached.

    add_items() fills `added` with the items created before the failure, and
    `already_there` with those that were in the list from the start.
    """

    def __init__(self, *args: object) -> None:
        super().__init__(*args)
        self.added: list[str] = []
        self.already_there: list[str] = []


class SessionExpired(FamilyWallError):
    """Missing or expired session: logging in again may fix it."""


class AuthFailed(FamilyWallError):
    """Missing or wrong credentials."""


class ListNotFound(FamilyWallError):
    """No list to add to: none is called `name`, or without a name there is no shopping list."""

    def __init__(self, name: str) -> None:
        super().__init__("list '%s' not found" % name if name else "no shopping list found")
        self.name = name


class ListAmbiguous(FamilyWallError):
    """Several lists are called `name`: adding to one of them would be a guess."""

    def __init__(self, name: str) -> None:
        super().__init__("more than one list is called '%s'" % name)
        self.name = name


@dataclass
class TargetList:
    id: str  # metaId, e.g. "taskList/<family>_<n>"
    name: str | None  # None for the family's built-in shopping list
    shopping: bool = True  # categories and suggestions only exist for shopping lists
    created: bool = False  # by this very request


@dataclass
class AddResult:
    added: list[str]
    list_name: str | None  # as TargetList.name
    category: str | None = None  # the category the user asked for, as named in FamilyWall
    category_created: bool = False  # no existing category matched, so it was created
    list_created: bool = False
    already_there: list[str] = field(default_factory=list)  # not added: still to buy in the list


@dataclass
class _Synced:
    """A FamilyWall collection (tasks, categories) kept in memory and updated
    with its sync token, so a warm Lambda only downloads what changed."""

    endpoint: str
    items: dict[str, dict[str, Any]] = field(default_factory=dict)  # metaId -> item
    token: str = ""

    def clear(self) -> None:
        self.items.clear()
        self.token = ""

    def refresh(self) -> list[dict[str, Any]]:
        try:
            result = _call(self.endpoint, {"syncToken": self.token} if self.token else {})
        except AuthFailed:
            raise
        except FamilyWallError:
            if not self.token:
                raise
            log.info("sync token refused on %s: downloading everything", self.endpoint)
            self.clear()
            return self.refresh()
        if not isinstance(result, dict):
            raise FamilyWallError("unexpected response on %s" % self.endpoint)
        if str(result.get("isSync")).lower() != "true":  # everything, not just the changes
            self.items.clear()
        for item in result.get("updatedCreated") or []:
            if isinstance(item, dict) and item.get("metaId"):
                self.items[str(item["metaId"])] = item
        for gone in result.get("deletedIds") or []:
            self.items.pop(str(gone.get("metaId") if isinstance(gone, dict) else gone), None)
        self.token = str(result.get("syncToken") or "")
        return list(self.items.values())


@dataclass
class _State:
    token: str | None = None  # access token of the current session
    login_refused: str = ""  # why FamilyWall refused the login during this request
    # the web app's identification, asked for by prepare() at this time.monotonic()
    prepared: tuple[float, Future[str]] | None = None
    # open connections no call is using, each with the time.monotonic() of its last call
    idle: queue.LifoQueue[tuple[float, http.client.HTTPConnection]] = field(default_factory=queue.LifoQueue)
    target_list: TargetList | None = None  # the list to add to when none is named
    lists: list[dict[str, Any]] = field(default_factory=list)
    # locale -> (item name, category number) pairs suggested by FamilyWall
    suggestions: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    tasks: _Synced = field(default_factory=lambda: _Synced("tasksync"))
    categories: _Synced = field(default_factory=lambda: _Synced("taskcategorysync"))


# A "warm" Lambda reuses module state across invocations: the session, the
# resolved list and what was already downloaded.
_state = _State()
_login_lock = threading.Lock()  # calls made at the same time share one login

# Created on import: loading the CA certificates takes CPU time, and a Lambda has
# much more of it while it starts than while it answers.
_tls = ssl.create_default_context()


def prepare() -> None:
    """Do ahead what every login needs: open the connections, ask for the identification.

    For a Lambda that is starting: it has much more CPU than while it answers, and
    opening encrypted connections takes a good part of the CPU time of a request.
    No credentials are sent. Whatever fails here is done again when it is needed.
    """
    pool = ThreadPoolExecutor(max_workers=PARALLEL + 1)
    _state.prepared = time.monotonic(), pool.submit(_read_web_client)
    wait([pool.submit(_open_ahead) for _ in range(PARALLEL)], timeout=1)
    pool.shutdown(wait=False)


def start_request() -> None:
    """Allow a new login attempt: within a request, a refused one is not repeated."""
    _state.login_refused = ""


def reset() -> None:
    """Forget everything, the resolved list and suggestions included."""
    start_request()
    _state.token = None
    _state.prepared = None
    while not _state.idle.empty():
        _state.idle.get()[1].close()
    _state.target_list = None
    _state.lists = []
    _state.suggestions.clear()
    _state.tasks.clear()
    _state.categories.clear()


def _base_url() -> str:
    url = env("FW_BASE_URL").strip() or DEFAULT_BASE_URL
    if not url.startswith(("https://", "http://")):
        raise FamilyWallError("FW_BASE_URL must be an http(s) URL")
    return url.rstrip("/")


def _new_connection(url: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    try:
        if url.scheme == "https":
            return http.client.HTTPSConnection(url.netloc, timeout=TIMEOUT, context=_tls)
        return http.client.HTTPConnection(url.netloc, timeout=TIMEOUT)
    except http.client.InvalidURL as exc:
        raise FamilyWallError("not a valid http(s) address: %s" % url.netloc) from exc


def _open_ahead() -> None:
    """Open a connection for a call to come. If it fails, that call will say why."""
    connection = _new_connection(urllib.parse.urlsplit(_base_url()))
    try:
        connection.connect()
    except OSError:
        connection.close()
    else:
        _state.idle.put((time.monotonic(), connection))


def _connection(url: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    """An open connection to FamilyWall that no other call is using, or a new one.

    Opening one takes a good part of the time of a call. The server drops a
    connection that stays unused.
    """
    while True:
        try:
            last_call, connection = _state.idle.get_nowait()
        except queue.Empty:
            break
        if time.monotonic() - last_call <= MAX_IDLE:
            return connection
        connection.close()
    return _new_connection(url)


def _http_error(name: str, status: int, body: str) -> FamilyWallError:
    log.error("HTTP STATUS: %s", status)
    log.error("HTTP BODY: %s", body[:3000])
    return FamilyWallError("HTTP %s on %s: %s" % (status, name, body[:1000]))


def _exchange(
    connection: http.client.HTTPConnection, name: str, path: str, form: bytes | None, headers: dict[str, str]
) -> tuple[int, str]:
    """POST a form, or GET if there is none. Returns the HTTP status and the response body.

    `name` stands for the request in errors and logs. A request that gets no answer
    is never repeated: FamilyWall may have carried it out, and creating an item again
    would duplicate it.
    """
    # Compressed, the past items shrink from hundreds of kilobytes to a few dozen.
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip", **headers}
    start = time.monotonic()
    try:
        connection.request("GET" if form is None else "POST", path, form, headers)
        with connection.getresponse() as resp:
            data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
    except (OSError, http.client.HTTPException, EOFError, zlib.error) as exc:
        connection.close()
        raise FamilyWallError(
            "network error on %s after %d ms: %s" % (name, _elapsed_ms(start), exc)
        ) from exc
    log.info("%s: %d ms", name, _elapsed_ms(start))
    return resp.status, data.decode("utf-8", "replace")


def _elapsed_ms(start: float) -> float:
    return (time.monotonic() - start) * 1000


def _post(endpoint: str, fields: dict[str, str], authorization: str) -> str:
    """Form-encoded POST to an API call. Returns the response body."""
    url = urllib.parse.urlsplit("%s/api/%s" % (_base_url(), endpoint))
    form = urllib.parse.urlencode({**fields, "partnerScope": "Family"}).encode("utf-8")
    headers = {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Authorization": authorization,
    }
    connection = _connection(url)
    status, body = _exchange(connection, endpoint, url.path, form, headers)
    _state.idle.put((time.monotonic(), connection))
    if status == 401:  # missing or expired access token, or refused credentials
        raise SessionExpired("HTTP 401 on %s" % endpoint)
    if not 200 <= status < 300:
        raise _http_error(endpoint, status, body)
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
            # 501 = missing or expired access token
            if kind == "un" and code == "501":
                raise SessionExpired(msg)
            raise FamilyWallError("%s rejected (%s/%s): %s" % (endpoint, kind, code, msg))

    r = a00.get("r")
    if not isinstance(r, dict) or "r" not in r:
        raise FamilyWallError("missing result on %s" % endpoint)
    return r["r"]


def _web_client() -> str:
    """The web app's client identification: the one prepare() has just asked for, or a new one."""
    prepared, _state.prepared = _state.prepared, None
    if prepared and time.monotonic() - prepared[0] <= MAX_IDLE:
        try:
            return prepared[1].result()
        except FamilyWallError as exc:
            log.info("asking again: %s", exc)
    return _read_web_client()


def _read_web_client() -> str:
    """The web app's client identification, which FamilyWall requires to log in.

    FamilyWall publishes it in the web app's configuration. It is read at every
    login, so that a new value is picked up by itself.
    """
    name = "the web app's configuration"
    url = urllib.parse.urlsplit(WEB_CONFIG_URL)
    connection = _new_connection(url)
    status, config = _exchange(connection, name, url.path, None, {})
    connection.close()  # the only call to this host
    if status != 200:
        raise _http_error(name, status, config)
    found = re.search(r"""BASIC_AUTHORIZATION\s*:\s*["'](Basic [A-Za-z0-9+/=]+)["']""", config)
    if not found:
        raise FamilyWallError("no client identification in the web app's configuration")
    return found.group(1)


def login() -> None:
    """Start a new session with FW_EMAIL and FW_PASSWORD."""
    email, password = env("FW_EMAIL"), env("FW_PASSWORD")
    if not email or not password:
        raise AuthFailed("FW_EMAIL / FW_PASSWORD not set")
    _state.token = None
    web_client = _web_client()
    credentials = {
        "identifier": email,
        "password": password,
        "tokentype": "Bearer",
        "deviceId": CLIENT_NAME,
    }
    try:
        body = _post(LOGIN, credentials, web_client)
    except SessionExpired as exc:
        raise AuthFailed(str(exc)) from exc
    try:
        result = _unwrap(body, LOGIN)
    except FamilyWallError as exc:
        raise AuthFailed(str(exc)) from exc

    token = result.get("access_token") if isinstance(result, dict) else None
    if not token:
        raise AuthFailed("login returned no access token")
    _state.token = str(token)


def _session(expired: str | None = None) -> str:
    """The access token: a new one if there is none, or if it is the `expired` one.

    Calls made at the same time may all need a login: the first one logs in,
    the others use its token, or fail like it if FamilyWall refused it.
    """
    with _login_lock:
        if _state.login_refused:
            raise AuthFailed(_state.login_refused)
        if _state.token in (None, expired):
            try:
                login()
            except AuthFailed as exc:
                _state.login_refused = str(exc)
                raise
        return str(_state.token)


def _call(endpoint: str, fields: dict[str, str] | None = None) -> Any:
    """Authenticated call. Logs in if needed, and once more if the session expired."""
    token = _session()
    try:
        return _unwrap(_post(endpoint, fields or {}, "Bearer " + token), endpoint)
    except SessionExpired:
        log.info("FamilyWall session expired on %s: logging in again", endpoint)
        token = _session(expired=token)
    return _unwrap(_post(endpoint, fields or {}, "Bearer " + token), endpoint)


def get_lists() -> list[dict[str, Any]]:
    result = _call("taskgettasklists")
    return result if isinstance(result, list) else []


def _as_target(chosen: dict[str, Any]) -> TargetList:
    # The built-in list's name is internal ("SYS-CAT-SHOPPINGLIST"): never spoken.
    name = None if chosen.get("systemId") else str(chosen.get("name", "")) or None
    return TargetList(str(chosen["metaId"]), name, chosen.get("taskListType") == SHOPPING_LIST)


def named_list(spoken: str) -> TargetList:
    """The list the user named, matched like a category name.

    Unlike with a category, one of several that match is never picked, and an unknown
    list is only created when the user agrees (see add_items()): in the wrong list,
    the family wouldn't see the item.
    Built-in lists can't be named, as FamilyWall only gives their internal names.
    """

    def called() -> list[dict[str, Any]]:
        names = [(str(lst.get("name") or ""), lst) for lst in _state.lists if not lst.get("systemId")]
        return categories.matches(spoken, names)

    found = called()
    if not found:  # nothing downloaded yet, or the list may be newer than that
        _state.lists = get_lists()
        found = called()
    if not found:
        raise ListNotFound(spoken)
    if len(found) > 1:
        raise ListAmbiguous(spoken)
    return _as_target(found[0])


def resolve_list() -> TargetList:
    """Return the list to add to when the user names none.

    The list named FW_LIST_NAME. If it is not set, the family's built-in shopping
    list (the one with a systemId), or failing that the first shopping list.
    """
    if _state.target_list:
        return _state.target_list

    lists = _state.lists = get_lists()
    wanted = env("FW_LIST_NAME").strip()
    if wanted:
        named = [lst for lst in lists if str(lst.get("name", "")).strip().lower() == wanted.lower()]
        if len(named) > 1:
            raise ListAmbiguous(wanted)
        chosen = named[0] if named else None
    else:
        shopping = [lst for lst in lists if lst.get("taskListType") == SHOPPING_LIST]
        chosen = next((lst for lst in shopping if lst.get("systemId")), None) or next(iter(shopping), None)
    if not chosen:
        raise ListNotFound(wanted)

    _state.target_list = _as_target(chosen)
    return _state.target_list


def _family_id(list_id: str) -> str:
    """ "taskList/123_456" -> "123": metaIds carry the family id."""
    return list_id.rsplit("/", 1)[-1].split("_", 1)[0]


def _suggestions(locale: str) -> list[tuple[str, str]]:
    """(item name, category number) pairs from FamilyWall's catalogue of suggestions.

    The catalogue is fixed per language, so a warm Lambda keeps it. Best
    effort: if FamilyWall refuses, items are simply added without a category.
    """
    if locale not in _state.suggestions:
        try:
            result = _call("taskgettasksuggestionswcat", {"tasklistType": SHOPPING_LIST, "locale": locale})
        except AuthFailed:
            raise
        except FamilyWallError as exc:
            log.warning("no category suggestions: %s", exc)
            return []
        pairs: list[tuple[str, str]] = []
        found = result.get("suggestions") if isinstance(result, dict) else None
        for suggestion in found if isinstance(found, list) else []:
            number = str(suggestion.get("categoryId") or "")
            names = [suggestion.get("value"), *(suggestion.get("alternates") or [])]
            pairs += [(n, number) for n in names if number and isinstance(n, str) and n.strip()]
        _state.suggestions[locale] = pairs
    return _state.suggestions[locale]


def get_categories(locale: str) -> list[Category]:
    """The shopping categories the user can pick: the family's own ones, and
    the built-in ones of the given language (FamilyWall returns all languages)."""
    language = locale[:2]
    cats: list[Category] = []
    for cat in _state.categories.refresh():
        if cat.get("taskListType") != SHOPPING_LIST:
            continue
        if cat.get("locale") not in (None, language):  # built-in, another language
            continue
        if cat.get("metaId") and cat.get("name"):
            synonyms = SYNONYMS.get(str(cat.get("systemCategoryId") or ""), ())
            cats.append(Category(str(cat["metaId"]), str(cat["name"]), synonyms))
    return cats


def _still_open(tasks: list[dict[str, Any]], list_id: str) -> list[dict[str, Any]]:
    """The tasks of the list that are not ticked off yet."""
    return [
        task
        for task in tasks
        if task.get("taskListId") == list_id and str(task.get("complete")).lower() != "true"
    ]


def _open_tasks() -> list[dict[str, Any]]:
    """The items still to buy in the target list."""
    list_id = resolve_list().id
    return _still_open(_state.tasks.refresh(), list_id)


def get_open_items() -> list[tuple[str, str]]:
    """The items still to buy in the target list, as (name, category name).

    The category name is empty for an item without one. Sorted by category,
    with the uncategorized items last.
    """
    names = {str(cat["metaId"]): str(cat.get("name") or "") for cat in _state.categories.refresh()}
    items = [
        (str(task.get("text") or ""), names.get(str(task.get("taskCategoryId") or ""), ""))
        for task in _open_tasks()
    ]
    return sorted(items, key=lambda item: (not item[1], item[1].lower(), item[0].lower()))


def _open_tasks_named(name: str) -> list[dict[str, Any]]:
    """The items still to buy with this whole name, ignoring case, accents and punctuation."""
    wanted = categories.normalize(name)
    tasks = [task for task in _open_tasks() if categories.normalize(str(task.get("text") or "")) == wanted]
    if not wanted or not tasks:
        raise FamilyWallError("no item to buy is called '%s'" % name)
    return tasks


def move_item(name: str, category: str, locale: str) -> tuple[str, str]:
    """Move an item still to buy to an existing category.

    Unlike add_items(), an unknown category is an error and is never created: a
    typo must not leave a new category behind.
    Returns the item and the category as named in FamilyWall.
    """
    tasks = _open_tasks_named(name)
    chosen = categories.best_match(category, get_categories(locale))
    if chosen is None:
        raise FamilyWallError("no category matches '%s' (%s)" % (category, locale))
    for task in tasks:
        # What FamilyWall's web app sends when an item is dragged onto a category
        _call("taskmove", {"taskId": str(task["metaId"]), "taskCategoryId": chosen.id})
    return str(tasks[0]["text"]), chosen.name


def find_item(name: str) -> tuple[str, str]:
    """The only item still to buy with this name, as (ID, name in FamilyWall)."""
    tasks = _open_tasks_named(name)
    if len(tasks) > 1:
        raise FamilyWallError("%d items to buy are called '%s'" % (len(tasks), name))
    return str(tasks[0]["metaId"]), str(tasks[0]["text"])


def rename_item(name: str, new_name: str) -> tuple[str, str]:
    """Rename an item still to buy, unless another one already has the new name.

    Returns the old and the new name as written in FamilyWall.
    """
    item_id, old_name = find_item(name)
    new_name = new_name.strip()
    if not new_name:
        raise FamilyWallError("the new name is empty")
    for task in _open_tasks():
        same_name = categories.normalize(str(task.get("text") or "")) == categories.normalize(new_name)
        if same_name and str(task["metaId"]) != item_id:
            raise FamilyWallError("'%s' is already in the list" % task["text"])
    # What FamilyWall's web app sends when an item is edited, with the changed field only
    _call("taskupdate2", {"taskId": item_id, "text": new_name})
    return old_name, new_name


def delete_item(item_id: str) -> None:
    """Delete an item for good, unlike ticking it off, which keeps it among the past items."""
    # What FamilyWall's web app sends when an item is deleted
    if str(_call("metadelete", {"id.0": item_id})).lower() != "true":
        raise FamilyWallError("FamilyWall did not confirm the deletion")


def _known_tasks() -> list[dict[str, Any]]:
    """Every task of the family, or none if FamilyWall can't tell: adding goes on without them."""
    try:
        return _state.tasks.refresh()
    except AuthFailed:
        raise
    except FamilyWallError as exc:
        log.warning("no past items: %s", exc)
        return []


def _history(
    tasks: list[dict[str, Any]], known: Future[list[Category]], might_match: Callable[[str], bool]
) -> dict[str, str]:
    """Item name index -> category metaId, from the family's own past items that might match.

    Each item goes where it was the last time it was added, as the app
    suggests while typing it. Only categories the user can still pick count:
    not deleted ones, nor built-in ones of another language. Best effort, like
    the catalogue.
    """
    try:
        visible = {c.id for c in known.result()}
    except AuthFailed:
        raise
    except FamilyWallError as exc:
        log.warning("past items not used: %s", exc)
        return {}
    alike = [task for task in tasks if isinstance(task.get("text"), str) and might_match(task["text"])]
    newest: dict[str, tuple[str, str]] = {}  # normalized name -> (name, category)
    for task in sorted(alike, key=lambda t: str(t.get("creationDate") or ""), reverse=True):
        text, category_id = str(task["text"]), str(task.get("taskCategoryId") or "")
        if category_id in visible and categories.normalize(text):
            newest.setdefault(categories.normalize(text), (text, category_id))
    return categories.build_index(newest.values())


def create_category(name: str, list_id: str, locale: str) -> Category:
    """Create a shopping category, the way the web app's "Manage categories" does."""
    result = _call(
        "taskcategoryput",
        {
            "name": name,
            "emoji": NEW_CATEGORY_EMOJI,
            "taskListType": SHOPPING_LIST,
            "tasklistId": list_id,
            "locale": locale[:2],
        },
    )
    if not isinstance(result, dict) or not result.get("metaId"):
        raise FamilyWallError("taskcategoryput returned no category")
    return Category(str(result["metaId"]), str(result.get("name") or name))


def create_list(name: str) -> TargetList:
    """Create a shopping list for the whole family, with the fields the web app's form sends."""
    result = _call("taskcreatelist", {"name": name, "taskListType": SHOPPING_LIST, "sharedToAll": "true"})
    if not isinstance(result, dict) or not result.get("metaId"):
        raise FamilyWallError("taskcreatelist returned no list")
    log.info("list '%s' created", name)
    _state.lists = []  # out of date now
    return TargetList(str(result["metaId"]), str(result.get("name") or name), shopping=True, created=True)


def _named_or_new_list(name: str) -> TargetList:
    try:
        return named_list(name)  # it may have been created in the meantime
    except ListNotFound:
        return create_list(name)


def add_items(
    items: list[str],
    locale: str,
    category: str | None = None,
    list_name: str | None = None,
    create: bool = False,
) -> AddResult:
    """Add the items one by one, and say where they went.

    They go to the list that best matches `list_name`, or to resolve_list() without it.
    If none matches, `create` creates it; otherwise ListNotFound is raised.

    An item still to buy in the list is not added again. Only the same name
    counts, ignoring case, accents and punctuation: a looser match could take
    one item for another, and the one asked for would never be bought.
    With `category`, all items go to the existing category that best matches
    it, or to a new one if none does. Without, each item goes where the family
    put it last time, or else to the category FamilyWall's catalogue suggests,
    if any (as when typing it in the app).
    If one item fails, the exception says which ones were added or already there.
    """
    # Most of the time goes waiting for FamilyWall: the connections are opened during
    # the login, then everything to read is asked for at once.
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        if not _state.token:
            for _ in range(PARALLEL - _state.idle.qsize()):
                pool.submit(_open_ahead)
        _session()
        if list_name:
            target = pool.submit(_named_or_new_list if create else named_list, list_name)
        else:
            target = pool.submit(resolve_list)
        tasks = pool.submit(_known_tasks)
        known = pool.submit(get_categories, locale)
        suggested = pool.submit(lambda: [] if category else _suggestions(locale))
        return _add(items, target.result(), tasks.result(), known, suggested, locale, category)


def _add(
    items: list[str],
    target: TargetList,
    tasks: list[dict[str, Any]],
    known: Future[list[Category]],
    suggested: Future[list[tuple[str, str]]],
    locale: str,
    category: str | None,
) -> AddResult:
    result = AddResult(added=[], list_name=target.name, list_created=target.created)
    to_buy = {categories.normalize(str(t.get("text") or "")) for t in _still_open(tasks, target.id)} - {""}
    result.already_there = [text for text in items if categories.normalize(text) in to_buy]
    missing = [text for text in items if text not in result.already_there]
    if result.already_there:
        log.info("%d already in the list, %d to add", len(result.already_there), len(missing))
    if missing:  # if not, a new category would be created for nothing
        try:
            _add_missing(missing, target, tasks, known, suggested, result, locale, category)
        except FamilyWallError as exc:
            exc.added, exc.already_there = result.added, result.already_there
            raise
    return result


def _add_missing(
    items: list[str],
    target: TargetList,
    tasks: list[dict[str, Any]],
    known: Future[list[Category]],
    suggested: Future[list[tuple[str, str]]],
    result: AddResult,
    locale: str,
    category: str | None,
) -> None:
    """Create the items, filling in `result` along the way: it stays true if one fails."""
    family = _family_id(target.id)
    chosen_id = ""
    history: dict[str, str] = {}
    might_match = categories.might_match(items)
    if target.shopping and category:
        chosen = categories.best_match(category, known.result())
        if chosen is None:
            chosen = create_category(category, target.id, locale)
            result.category_created = True
        log.info(
            "category '%s' -> %s (%s)",
            category,
            chosen.name,
            "created" if result.category_created else "existing",
        )
        chosen_id, result.category = chosen.id, chosen.name
    elif target.shopping:
        history = _history(tasks, known, might_match)

    for text in items:
        category_id = chosen_id or categories.lookup(history, text) or ""
        if not category_id and target.shopping and not category:
            alike = [pair for pair in suggested.result() if might_match(pair[0])]
            number = categories.lookup(categories.build_index(alike), text)
            category_id = "taskCategory/%s_%s" % (family, number) if number else ""
        # The same fields FamilyWall's web app sends when adding an item
        _call(
            "taskcreate2",
            {
                "taskListId": target.id,
                "text": text,
                "taskCategoryId": category_id,
                "dueDate": "$empty",
                "picture": "$empty",
                "assignee": "$empty",
            },
        )
        result.added.append(text)
