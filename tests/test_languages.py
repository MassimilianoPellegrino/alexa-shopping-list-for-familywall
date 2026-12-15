"""Choosing the language from the Alexa locale, and the skill's interaction models."""

import json
import pathlib

import pytest

from app.languages import ENGLISH, ITALIAN, LANGUAGES, familywall_locale, for_locale

MODELS = pathlib.Path(__file__).parent.parent / "skill-package" / "interactionModels" / "custom"


@pytest.mark.parametrize(
    "locale, language",
    [
        ("en-US", ENGLISH),
        ("en-GB", ENGLISH),
        ("en-IN", ENGLISH),
        ("it-IT", ITALIAN),
        ("de-DE", ENGLISH),  # no German: English is the fallback
        (None, ENGLISH),  # no locale in the request: DEFAULT_LOCALE, English
    ],
)
def test_language_for_locale(locale, language):
    assert for_locale(locale) is language


def test_familywall_spells_locales_with_an_underscore():
    assert familywall_locale("en-GB") == "en_GB"
    assert familywall_locale(None) == "en_US"


def _model(path):
    return json.loads(path.read_text(encoding="utf-8"))["interactionModel"]["languageModel"]


@pytest.mark.parametrize("path", sorted(MODELS.glob("*.json")), ids=lambda p: p.name)
def test_every_model_has_a_language_and_the_same_intents(path):
    model = _model(path)
    assert path.stem[:2] in LANGUAGES
    assert model["invocationName"] == model["invocationName"].lower()
    names = [i["name"] for i in model["intents"]]
    assert names == [i["name"] for i in _model(MODELS / "it-IT.json")["intents"]]
    (add,) = (i for i in model["intents"] if i["name"] == "AddItemIntent")
    assert all("{item}" in s for s in add["samples"])
    assert len(set(add["samples"])) == len(add["samples"])
    # "yes, add bread" / "sì, aggiungi pane" after "Anything else?" / "Vuoi aggiungere altro?"
    assert any(s.startswith(("sì ", "yes ")) for s in add["samples"])


def test_the_english_models_are_the_same():
    assert _model(MODELS / "en-US.json") == _model(MODELS / "en-GB.json")


@pytest.mark.parametrize(
    "path, said",
    [
        ("it-IT.json", "no basta grazie"),
        ("it-IT.json", "zitta"),
        ("it-IT.json", "no grazie è tutto"),
        ("en-US.json", "no thanks that's all"),
        ("en-GB.json", "never mind"),
    ],
)
def test_everyday_ways_to_stop_are_samples(path, said):
    (stop,) = (i for i in _model(MODELS / path)["intents"] if i["name"] == "AMAZON.StopIntent")
    assert said in stop["samples"]
    assert len(set(stop["samples"])) == len(stop["samples"])


def test_the_models_match_the_stop_phrase_generator():
    import sys

    sys.path.insert(0, str(MODELS.parent.parent.parent / "scripts"))
    import stop_phrases

    for path in sorted(MODELS.glob("*.json")):
        (stop,) = (i for i in _model(path)["intents"] if i["name"] == "AMAZON.StopIntent")
        assert stop["samples"] == stop_phrases.samples(path.stem[:2]), path.name
