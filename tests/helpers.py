"""Builders for the JSON events Alexa sends to the Lambda."""

SKILL_ID = "amzn1.ask.skill.test-skill"
USER_ID = "amzn1.ask.account.test-user"


def alexa_event(request, skill_id=SKILL_ID, user_id=USER_ID, new=True, after=None):
    """new=False: a request inside a conversation the user opened earlier.

    after: the skill's previous response, whose session attributes Alexa sends back.
    """
    return {
        "session": {
            "new": new and after is None,
            "attributes": (after or {}).get("sessionAttributes", {}),
            "application": {"applicationId": skill_id},
            "user": {"userId": user_id},
        },
        "request": request,
    }


def _with_locale(request, locale):
    if locale:
        request["locale"] = locale
    return request


def launch(locale=None, **kwargs):
    return alexa_event(_with_locale({"type": "LaunchRequest"}, locale), **kwargs)


def intent(name, item=None, locale=None, **kwargs):
    slots = {}
    if item is not None:
        slots["item"] = {"name": "item", "value": item}
    request = {"type": "IntentRequest", "intent": {"name": name, "slots": slots}}
    return alexa_event(_with_locale(request, locale), **kwargs)


def speech(response):
    return response.get("response", {}).get("outputSpeech", {}).get("text")


def ends_session(response):
    return response.get("response", {}).get("shouldEndSession")
