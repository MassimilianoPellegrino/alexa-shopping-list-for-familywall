"""Write the ways to end a conversation into the interaction models.

After "Anything else?" / "Vuoi aggiungere altro?" people end in many ways:
"no thanks, that's all", "be quiet", or in Italian "no, basta grazie". Alexa's
NLU only partly generalizes from the sample utterances, so every combination of
an opening ("no", "no thanks"...), a core phrase and a closing ("thanks"...)
becomes a sample of AMAZON.StopIntent. Edit the lists below, then run:

    python scripts/stop_phrases.py

and paste the changed models into the Alexa Developer Console.
"""

import itertools
import json
import pathlib

MODELS = pathlib.Path(__file__).resolve().parent.parent / "skill-package" / "interactionModels" / "custom"

PHRASES = {
    "it": {
        "openings": ["", "no", "no grazie", "ok"],
        "cores": [
            "basta",
            "basta così",
            "ho finito",
            "abbiamo finito",
            "è tutto",
            "niente altro",
            "nient'altro",
            "niente",
            "nulla",
            "zitta",
            "stai zitta",
            "silenzio",
            "lascia stare",
            "lascia perdere",
            "fermati",
            "a posto",
            "sono a posto",
            "siamo a posto",
            "va bene così",
            "chiudi",
            "esci",
            "fine",
            "stop",
        ],
        "closings": ["", "grazie"],
    },
    "en": {
        "openings": ["", "no", "no thanks", "okay"],
        "cores": [
            "that's all",
            "that's it",
            "that's everything",
            "nothing else",
            "nothing",
            "I'm done",
            "we're done",
            "done",
            "all done",
            "I'm good",
            "I'm all set",
            "all set",
            "shut up",
            "be quiet",
            "quiet",
            "never mind",
            "stop",
            "exit",
            "quit",
        ],
        "closings": ["", "thanks", "thank you"],
    },
}

# Already built-in intents: left to Alexa, not repeated as samples.
BUILT_IN = {"stop", "no", "no grazie", "no thanks"}


def samples(language: str) -> list[str]:
    p = PHRASES[language]
    found: list[str] = []
    for opening, core, closing in itertools.product(p["openings"], p["cores"], p["closings"]):
        phrase = " ".join(w for w in (opening, core, closing) if w)
        if phrase not in BUILT_IN and phrase not in found:
            found.append(phrase)
    return found


def main() -> None:
    for path in sorted(MODELS.glob("*.json")):
        model = json.loads(path.read_text(encoding="utf-8"))
        for intent in model["interactionModel"]["languageModel"]["intents"]:
            if intent["name"] == "AMAZON.StopIntent":
                intent["samples"] = samples(path.stem[:2])
        path.write_text(
            json.dumps(model, ensure_ascii=False, indent=4) + "\n", encoding="utf-8", newline="\n"
        )
        print("%s: %d ways to stop" % (path.name, len(samples(path.stem[:2]))))


if __name__ == "__main__":
    main()
