"""Alexa skill (it-IT) that adds items to the FamilyWall shopping list.

No external dependencies: standard library only, so this single file can be
uploaded to AWS Lambda as is (Python 3.12, handler: lambda_function.lambda_handler).

WARNING: FamilyWall has no public API. This code uses the web app's private
calls (protocol reverse-engineered by the community, see
github.com/ryanhunt/familywall-api). It may stop working at any time if
FamilyWall changes something.

Environment variables:
  FW_EMAIL, FW_PASSWORD   FamilyWall credentials (required)
  FW_LIST_ID              target list ID (optional; skips the list lookup)
  FW_LIST_NAME            exact list name (optional; default: the first
                          list of type SHOPPING_LIST)
  ALEXA_SKILL_ID          amzn1.ask.skill.... (required: other skills are rejected)
  ALEXA_USER_IDS          allowed Alexa userIds, comma separated (required;
                          rejected requests log the caller's userId)
  FW_SPLIT_AND            "true" (default): "latte e pane" -> two items
  FW_BASE_URL             default https://api.familywall.com

Command line usage, to test without Alexa (reads .env, see scripts/pull_env.py):
  python lambda_function.py list
  python lambda_function.py add "latte, pane e uova"

Note: the sentences Alexa speaks are in Italian on purpose (it-IT skill).
"""

import http.cookiejar
import json
import logging
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger()
log.setLevel(logging.INFO)


def _load_dotenv(path):
    """Local testing only: read KEY=value lines from .env (see scripts/pull_env.py).

    Variables already set in the environment take precedence.
    """
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    _load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

BASE_URL = os.environ.get("FW_BASE_URL", "https://api.familywall.com").rstrip("/")
TIMEOUT = 3  # Alexa allows ~8 seconds in total


def _cfg(name, default=""):
    return os.environ.get(name, default)


# --------------------------------------------------------------------------
# FamilyWall client
# --------------------------------------------------------------------------

class FamilyWallError(Exception):
    pass


class SessionExpired(FamilyWallError):
    pass


class AuthFailed(FamilyWallError):
    pass


# A "warm" Lambda reuses these values across invocations.
_state = {"token": None, "list_id": None, "list_name": None}

# All FamilyWall session cookies, not just JSESSIONID: the server sits behind
# an AWS load balancer that uses AWSALB/AWSALBCORS to route every request to
# the same node as the login. Without these cookies a request may land on
# another node, which doesn't know the session and answers
# "not allowed by ruleset NOAUTHENT".
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


def _reset_session():
    _jar.clear()
    _state["token"] = None


def _has_cookie(name):
    return any(c.name == name for c in _jar)


def _post(endpoint, fields, authed=True):
    """Form-urlencoded POST. Returns the response body.

    Cookies (JSESSIONID, AWSALB, ...) are handled by _opener through _jar.
    """
    form = dict(fields)
    form["partnerScope"] = "Family"
    headers = {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent": "FamilyWallAlexa/1.0"
    }
    if authed:
        if not _state["token"] or not _has_cookie("JSESSIONID"):
            raise SessionExpired("no session")
        headers["tokencsrf"] = _state["token"]
    # The URL is always BASE_URL (https by default) + a fixed endpoint name.
    req = urllib.request.Request(  # noqa: S310
        "%s/api/%s" % (BASE_URL, endpoint),
        data=urllib.parse.urlencode(form).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with _opener.open(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")

        log.error("HTTP STATUS: %s", exc.code)
        log.error("HTTP BODY: %s", body[:3000])

        raise FamilyWallError(
            "HTTP %s on %s: %s" % (exc.code, endpoint, body[:1000])
        ) from exc

    except OSError as exc:
        raise FamilyWallError(
            "network error on %s: %s" % (endpoint, exc)
        ) from exc
    return body


def _unwrap(body, endpoint):
    """Extract a00.r.r. HTTP 200 is not enough: errors are inside the JSON."""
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


def _login():
    email, password = _cfg("FW_EMAIL"), _cfg("FW_PASSWORD")
    if not email or not password:
        raise AuthFailed("FW_EMAIL / FW_PASSWORD not set")
    # Start from scratch: new session and load balancer cookies.
    _reset_session()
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
    _state["token"] = token


def _call(endpoint, fields=None):
    if not _state["token"]:
        _login()

    for attempt in (1, 2):
        try:
            body = _post(endpoint, fields or {})
            # Important: _unwrap must also be inside the try
            return _unwrap(body, endpoint)

        except SessionExpired:
            _reset_session()

            if attempt == 2:
                raise

            log.info("FamilyWall session expired on %s: logging in again", endpoint)
            _login()


def get_lists():
    result = _call("taskgettasklists", {})
    return result if isinstance(result, list) else []


def resolve_list():
    """Return (metaId, name) of the target list."""

    if _state["list_id"]:
        return _state["list_id"], _state["list_name"]

    # If the ID is configured there is no need to fetch the lists.
    configured_id = _cfg("FW_LIST_ID").strip()

    if configured_id:
        _state["list_id"] = configured_id
        # Spoken by Alexa ("alla lista della spesa"), hence Italian.
        _state["list_name"] = _cfg("FW_LIST_NAME", "della spesa")
        return _state["list_id"], _state["list_name"]

    lists = get_lists()
    wanted = _cfg("FW_LIST_NAME").strip().lower()

    if wanted:
        chosen = next(
            (lst for lst in lists
             if str(lst.get("name", "")).strip().lower() == wanted),
            None
        )
        if not chosen:
            raise FamilyWallError("list '%s' not found" % wanted)
    else:
        chosen = next(
            (lst for lst in lists
             if lst.get("taskListType") == "SHOPPING_LIST"),
            None
        )
        if not chosen:
            raise FamilyWallError("no shopping list found")

    _state["list_id"] = chosen["metaId"]
    _state["list_name"] = chosen.get("name", "della spesa")

    return _state["list_id"], _state["list_name"]


def add_items(items):
    """Add the items one by one. Return (added, list_name).

    If one fails, the exception carries the ones already added (exc.added).
    """
    list_id, list_name = resolve_list()
    added = []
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


# --------------------------------------------------------------------------
# Speech parsing (Italian input)
# --------------------------------------------------------------------------

# Strips a trailing "alla lista della spesa", "nella mia lista", "in spesa"...
# Also when it is all that was said, so it never becomes an item itself.
_TRAILING = re.compile(
    r"(?:^|\s+)(?:alla|nella|sulla|in)\s+(?:mia\s+)?(?:lista(?:\s+della\s+spesa)?|spesa)\s*$",
    re.IGNORECASE,
)


def parse_items(raw):
    """Split "latte, pane e uova" into ["Latte", "Pane", "Uova"] (deduplicated)."""
    raw = _TRAILING.sub("", (raw or "").strip())
    if _cfg("FW_SPLIT_AND", "true").lower() == "true":
        parts = re.split(r"\s*,\s*|\s+e\s+", raw)
    else:
        parts = re.split(r"\s*,\s*", raw)
    items, seen = [], set()
    for p in parts:
        p = p.strip(" .")
        if p and p.lower() not in seen:
            seen.add(p.lower())
            items.append(p[0].upper() + p[1:])
    return items


def _join(items):
    """Join items the Italian way: "a, b e c"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " e " + items[-1]


# --------------------------------------------------------------------------
# Alexa handler (raw JSON, no SDK). Spoken sentences are Italian (it-IT).
# --------------------------------------------------------------------------

def _reply(text, end=True, reprompt=None):
    r = {"version": "1.0", "response": {
        "outputSpeech": {"type": "PlainText", "text": text},
        "shouldEndSession": end,
    }}
    if reprompt:
        r["response"]["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return r


def _authorized(event):
    """Fail closed: accept only the configured skill and Alexa users.

    If ALEXA_SKILL_ID or ALEXA_USER_IDS is missing, every request is rejected.
    Rejected requests log the caller's userId, so the owner can always find
    the value to put in ALEXA_USER_IDS.
    """
    skill_id = _cfg("ALEXA_SKILL_ID").strip()
    allowed = {u.strip() for u in _cfg("ALEXA_USER_IDS").split(",") if u.strip()}
    app_id = event.get("session", {}).get("application", {}).get("applicationId") \
        or event.get("context", {}).get("System", {}).get("application", {}).get("applicationId")
    uid = event.get("session", {}).get("user", {}).get("userId") \
        or event.get("context", {}).get("System", {}).get("user", {}).get("userId")
    if not skill_id or not allowed:
        log.error("request rejected: ALEXA_SKILL_ID and ALEXA_USER_IDS must both be set "
                  "(request skill %s, userId %s)", app_id, uid)
        return False
    if app_id != skill_id:
        log.warning("request rejected: skill %s not allowed", app_id)
        return False
    if uid not in allowed:
        log.warning("request rejected: Alexa user not allowed: %s", uid)
        return False
    return True


def _handle_add(intent):
    slot = (intent.get("slots") or {}).get("item") or {}
    items = parse_items(slot.get("value"))
    if not items:
        return _reply("Non ho capito cosa aggiungere. Prova a dire: aggiungi latte.",
                      end=False, reprompt="Cosa vuoi aggiungere?")
    try:
        added, list_name = add_items(items)
    except AuthFailed:
        log.exception("login failed")
        return _reply("Non riesco ad accedere a Family Wall. Controlla email e password della skill.")
    except FamilyWallError as exc:
        log.exception("FamilyWall error")
        done = getattr(exc, "added", [])
        if done:
            return _reply("Ho aggiunto solo %s, poi Family Wall ha dato errore." % _join(done))
        return _reply("Non sono riuscito ad aggiungere %s. Riprova tra poco." % _join(items))
    return _reply("Ho aggiunto %s alla lista %s." % (_join(added), list_name))


def lambda_handler(event, context=None):
    if not _authorized(event):
        return _reply("Questa skill non e' autorizzata.")

    # Don't reuse FamilyWall sessions across Alexa invocations
    _reset_session()

    req = event.get("request", {})
    rtype = req.get("type")

    if rtype == "LaunchRequest":
        return _reply("Dimmi cosa aggiungere alla lista, per esempio: aggiungi latte.",
                      end=False, reprompt="Cosa vuoi aggiungere?")
    if rtype == "IntentRequest":
        intent = req.get("intent", {})
        name = intent.get("name")
        if name == "AddItemIntent":
            return _handle_add(intent)
        if name == "AMAZON.HelpIntent":
            return _reply("Puoi dire: aggiungi latte e pane. "
                          "Aggiungo gli articoli alla tua lista di Family Wall.",
                          end=False, reprompt="Cosa vuoi aggiungere?")
        if name in ("AMAZON.CancelIntent", "AMAZON.StopIntent", "AMAZON.NavigateHomeIntent"):
            return _reply("Ok, a presto.")
        return _reply("Non ho capito. Prova a dire: aggiungi latte.", end=False,
                      reprompt="Cosa vuoi aggiungere?")
    return {"version": "1.0", "response": {}}  # SessionEndedRequest etc.


# --------------------------------------------------------------------------
# Command line testing
# --------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "list":
        for lst in get_lists():
            print("%-14s %-30s %s" % (lst.get("taskListType"), lst.get("name"), lst.get("metaId")))
    elif cmd == "add" and len(sys.argv) > 2:
        items = parse_items(sys.argv[2])
        print("Items:", items)
        added, name = add_items(items)
        print("Added to '%s': %s" % (name, added))
    else:
        print(__doc__)
