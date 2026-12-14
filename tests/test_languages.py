"""Choosing the language from the Alexa locale, and the skill's interaction models."""

import json
import pathlib

import pytest

from familywall_alexa.languages import ENGLISH, ITALIAN, LANGUAGES, familywall_locale, for_locale

MODELS = pathlib.Path(__file__).parent.parent / "skill-package" / "interactionModels" / "custom"


@pytest.mark.parametrize("locale, language", [
    ("it-IT", ITALIAN), ("en-US", ENGLISH), ("en-GB", ENGLISH), ("en-IN", ENGLISH),
    ("de-DE", ENGLISH),   # no German: English is the fallback
    (None, ITALIAN),      # no locale in the request: the original language
])
def test_language_for_locale(locale, language):
    assert for_locale(locale) is language


def test_familywall_spells_locales_with_an_underscore():
    assert familywall_locale("en-GB") == "en_GB"
    assert familywall_locale(None) == "it_IT"


def _model(path):
    return json.loads(path.read_text(encoding="utf-8"))["interactionModel"]["languageModel"]


@pytest.mark.parametrize("path", sorted(MODELS.glob("*.json")), ids=lambda p: p.name)
def test_every_model_has_a_language_and_the_same_intents(path):
    model = _model(path)
    assert path.stem[:2] in LANGUAGES
    assert model["invocationName"] == model["invocationName"].lower()
    names = [i["name"] for i in model["intents"]]
    assert names == [i["name"] for i in _model(MODELS / "it-IT.json")["intents"]]
    add, = (i for i in model["intents"] if i["name"] == "AddItemIntent")
    assert all("{item}" in s for s in add["samples"])
    assert len(set(add["samples"])) == len(add["samples"])


def test_the_english_models_are_the_same():
    assert _model(MODELS / "en-US.json") == _model(MODELS / "en-GB.json")
