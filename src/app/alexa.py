"""Alexa request handling, on the raw JSON (no SDK).

Each request carries its locale: the replies and the parsing follow it
(see languages.py).

A one-shot request ("ask family wall to add milk") ends after the reply. In a
conversation the user opened ("open family wall"), the skill asks for more after
each addition, until the user says no or stop.
"""

import logging
from typing import Any

from app import familywall
from app.config import env
from app.languages import Language, familywall_locale, for_locale
from app.speech import join_items, parse_request, say_name

log = logging.getLogger(__name__)

Event = dict[str, Any]
Response = dict[str, Any]


def reply(text: str, end: bool = True, reprompt: str | None = None) -> Response:
    response: Response = {
        "version": "1.0",
        "response": {
            "outputSpeech": {"type": "PlainText", "text": text},
            "shouldEndSession": end,
        },
    }
    if reprompt:
        response["response"]["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
    return response


def _caller(event: Event) -> tuple[str | None, str | None]:
    """Return (skill id, Alexa userId) of the request: from the session, or the context."""
    session = event.get("session", {})
    system = event.get("context", {}).get("System", {})
    app_id = session.get("application", {}).get("applicationId") or system.get("application", {}).get(
        "applicationId"
    )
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
        log.error(
            "request rejected: ALEXA_SKILL_ID and ALEXA_USER_IDS must both be set "
            "(request skill %s, userId %s)",
            app_id,
            user_id,
        )
        return False
    if app_id != skill_id:
        log.warning("request rejected: skill %s not allowed", app_id)
        return False
    if user_id not in allowed:
        log.warning("request rejected: Alexa user not allowed: %s", user_id)
        return False
    return True


def _ask(text: str, lang: Language) -> Response:
    """A reply that keeps the microphone open for what to add."""
    return reply(text, end=False, reprompt=lang.ask_again)


def _in_conversation(event: Event) -> bool:
    """True when the session was opened before this request (by "open family wall")."""
    return event.get("session", {}).get("new") is False


def _done(text: str, lang: Language, conversation: bool) -> Response:
    """The reply to a successful addition: in a conversation, also ask for more."""
    if conversation:
        return reply("%s %s" % (text, lang.anything_else), end=False, reprompt=lang.anything_else_again)
    return reply(text)


def _also_there(items: list[str], lang: Language) -> str:
    """The sentence that names the items already in the list, after another one."""
    return " " + lang.also_there[len(items) > 1].format(items=join_items(items, lang)) if items else ""


def _outcome(result: familywall.AddResult, lang: Language, conversation: bool) -> str:
    """What was added and where, and what was already in the list."""
    name = None if result.list_name is None else say_name(result.list_name, lang)
    single_sentence = not conversation
    if not result.added:
        where = (lang.in_shopping_list if name is None else lang.in_named_list)[single_sentence]
        template = lang.already_there[len(result.already_there) > 1]
        return template.format(items=join_items(result.already_there, lang), where=where.format(name=name))

    where = (lang.to_shopping_list if name is None else lang.to_named_list)[single_sentence].format(name=name)
    added = join_items(result.added, lang)
    if result.category is None:
        text = lang.added.format(items=added, where=where)
    else:
        template = lang.added_in_new_category if result.category_created else lang.added_in_category
        text = template.format(items=added, where=where, category=say_name(result.category, lang))
    return text + _also_there(result.already_there, lang)


def _handle_add(intent: dict[str, Any], locale: str | None, lang: Language, conversation: bool) -> Response:
    slot = (intent.get("slots") or {}).get("item") or {}
    items, category, list_name = parse_request(slot.get("value"), lang)
    if not items:
        return _ask(lang.nothing_to_add, lang)
    try:
        result = familywall.add_items(items, familywall_locale(locale), category, list_name)
    except familywall.AuthFailed:
        log.exception("login failed")
        return reply(lang.login_failed)
    except familywall.ListNotFound as exc:
        log.exception("no list to add to")
        return reply(lang.list_not_found.format(name=say_name(exc.name, lang)) if exc.name else lang.no_list)
    except familywall.ListAmbiguous as exc:
        log.exception("no list to add to")
        return reply(lang.list_ambiguous.format(name=say_name(exc.name, lang)))
    except familywall.FamilyWallError as exc:
        log.exception("FamilyWall error")
        if exc.added:
            text = lang.partly_added.format(items=join_items(exc.added, lang))
        else:
            failed = [item for item in items if item not in exc.already_there]
            text = lang.not_added.format(items=join_items(failed, lang))
        return reply(text + _also_there(exc.already_there, lang))

    return _done(_outcome(result, lang, conversation), lang, conversation)


def handle(event: Event) -> Response:
    request = event.get("request", {})
    locale = request.get("locale")
    lang = for_locale(locale)
    if not is_authorized(event):
        return reply(lang.not_authorized)

    familywall.start_request()

    request_type = request.get("type")
    name = request.get("intent", {}).get("name") if request_type == "IntentRequest" else None
    log.info(
        "%s %s, %s, %s",
        request_type,
        name or "",
        locale,
        "conversation" if _in_conversation(event) else "new session",
    )
    if request_type == "LaunchRequest":
        return _ask(lang.launch, lang)
    if request_type == "IntentRequest":
        intent = request.get("intent", {})
        if name == "AddItemIntent":
            return _handle_add(intent, locale, lang, _in_conversation(event))
        if name == "AMAZON.HelpIntent":
            return _ask(lang.help, lang)
        if name == "AMAZON.YesIntent":  # "yes" to "Anything else?"
            return _ask(lang.ask_again, lang)
        if name in (
            "AMAZON.NoIntent",
            "AMAZON.CancelIntent",
            "AMAZON.StopIntent",
            "AMAZON.NavigateHomeIntent",
        ):
            return reply(lang.goodbye)
        return _ask(lang.not_understood, lang)
    return {"version": "1.0", "response": {}}  # SessionEndedRequest etc.
