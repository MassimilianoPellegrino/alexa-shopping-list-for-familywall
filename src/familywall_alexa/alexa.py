"""Alexa request handling, on the raw JSON (no SDK).

The sentences Alexa speaks are Italian on purpose: the skill is it-IT.
"""

import logging
from typing import Any

from familywall_alexa import familywall
from familywall_alexa.config import env
from familywall_alexa.speech import join_items, parse_request, say_name

log = logging.getLogger(__name__)

Event = dict[str, Any]
Response = dict[str, Any]

ASK_AGAIN = "Cosa vuoi aggiungere?"


def reply(text: str, end: bool = True, reprompt: str | None = None) -> Response:
    response: Response = {"version": "1.0", "response": {
        "outputSpeech": {"type": "PlainText", "text": text},
        "shouldEndSession": end,
    }}
    if reprompt:
        response["response"]["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return response


def _caller(event: Event) -> tuple[str | None, str | None]:
    """Return (skill id, Alexa userId) of the request: from the session, or the context."""
    session = event.get("session", {})
    system = event.get("context", {}).get("System", {})
    app_id = session.get("application", {}).get("applicationId") \
        or system.get("application", {}).get("applicationId")
    user_id = session.get("user", {}).get("userId") or system.get("user", {}).get("userId")
    return app_id, user_id


def is_authorized(event: Event) -> bool:
    """Fail closed: accept only the configured skill and Alexa users.

    If ALEXA_SKILL_ID or ALEXA_USER_IDS is missing, every request is rejected.
    Rejected requests log the caller's userId, so the owner can always find
    the value to put in ALEXA_USER_IDS.
    """
    skill_id = env("ALEXA_SKILL_ID").strip()
    allowed = {u.strip() for u in env("ALEXA_USER_IDS").split(",") if u.strip()}
    app_id, user_id = _caller(event)
    if not skill_id or not allowed:
        log.error("request rejected: ALEXA_SKILL_ID and ALEXA_USER_IDS must both be set "
                  "(request skill %s, userId %s)", app_id, user_id)
        return False
    if app_id != skill_id:
        log.warning("request rejected: skill %s not allowed", app_id)
        return False
    if user_id not in allowed:
        log.warning("request rejected: Alexa user not allowed: %s", user_id)
        return False
    return True


def _handle_add(intent: dict[str, Any]) -> Response:
    slot = (intent.get("slots") or {}).get("item") or {}
    items, category = parse_request(slot.get("value"))
    if not items:
        return reply("Non ho capito cosa aggiungere. Prova a dire: aggiungi latte.",
                     end=False, reprompt=ASK_AGAIN)
    try:
        result = familywall.add_items(items, category=category)
    except familywall.AuthFailed:
        log.exception("login failed")
        return reply("Non riesco ad accedere a Family Wall. Controlla email e password della skill.")
    except familywall.FamilyWallError as exc:
        log.exception("FamilyWall error")
        if exc.added:
            return reply("Ho aggiunto solo %s, poi Family Wall ha dato errore." % join_items(exc.added))
        return reply("Non sono riuscito ad aggiungere %s. Riprova tra poco." % join_items(items))
    where = "alla lista della spesa" if result.list_name is None \
        else "alla lista %s" % say_name(result.list_name)
    if result.category is None:
        return reply("Ho aggiunto %s %s." % (join_items(result.added), where))
    kind = "nella nuova categoria" if result.category_created else "nella categoria"
    return reply("Ho aggiunto %s %s, %s %s." % (
        join_items(result.added), where, kind, say_name(result.category)))


def handle(event: Event) -> Response:
    if not is_authorized(event):
        return reply("Questa skill non e' autorizzata.")

    # Don't reuse FamilyWall sessions across Alexa invocations
    familywall.reset_session()

    request = event.get("request", {})
    request_type = request.get("type")

    if request_type == "LaunchRequest":
        return reply("Dimmi cosa aggiungere alla lista, per esempio: aggiungi latte.",
                     end=False, reprompt=ASK_AGAIN)
    if request_type == "IntentRequest":
        intent = request.get("intent", {})
        name = intent.get("name")
        if name == "AddItemIntent":
            return _handle_add(intent)
        if name == "AMAZON.HelpIntent":
            return reply("Puoi dire: aggiungi latte e pane. Oppure: aggiungi mele "
                         "nella categoria frutta. Aggiungo gli articoli alla tua lista "
                         "di Family Wall.",
                         end=False, reprompt=ASK_AGAIN)
        if name in ("AMAZON.CancelIntent", "AMAZON.StopIntent", "AMAZON.NavigateHomeIntent"):
            return reply("Ok, a presto.")
        return reply("Non ho capito. Prova a dire: aggiungi latte.", end=False, reprompt=ASK_AGAIN)
    return {"version": "1.0", "response": {}}  # SessionEndedRequest etc.
