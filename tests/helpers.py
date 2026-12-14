"""Builders for the JSON events Alexa sends to the Lambda."""

SKILL_ID = "amzn1.ask.skill.test-skill"
USER_ID = "amzn1.ask.account.test-user"


def alexa_event(request, skill_id=SKILL_ID, user_id=USER_ID):
    return {
        "session": {
            "application": {"applicationId": skill_id},
            "user": {"userId": user_id},
        },
        "request": request,
    }


def launch(**kwargs):
    return alexa_event({"type": "LaunchRequest"}, **kwargs)


def intent(name, item=None, **kwargs):
    slots = {}
    if item is not None:
        slots["item"] = {"name": "item", "value": item}
    return alexa_event({"type": "IntentRequest", "intent": {"name": name, "slots": slots}}, **kwargs)


def speech(response):
    return response.get("response", {}).get("outputSpeech", {}).get("text")


def ends_session(response):
    return response.get("response", {}).get("shouldEndSession")
