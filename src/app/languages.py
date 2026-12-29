"""Everything that depends on the language of the request: English and Italian.

Alexa sends the locale of every request ("en-US", "en-GB", "it-IT"...). The
language picks how a sentence is split into items and a category, and the
sentences Alexa speaks. The replies are in English and Italian on purpose:
they are what the user hears.
"""

import re
from dataclasses import dataclass

# Used when a request carries no locale, and by the command line without a LOCALE.
DEFAULT_LOCALE = "en-US"


@dataclass(frozen=True)
class Language:
    code: str  # "en", "it": also FamilyWall's category language
    conjunction: str  # splits items ("milk and bread") and joins them back
    trailing: re.Pattern[str]  # a trailing "to the shopping list", to drop: the default list
    named_list: re.Pattern[str]  # groups: items, name (and before, for "the X list")
    category: re.Pattern[str]  # groups: items, name (and before, for "the X category")
    article: re.Pattern[str]  # a leading "the", "a", "il", "una"..., dropped from each item
    affirmation: re.Pattern[str]  # a leading "yes", "ok", "sì"..., dropped from what was said
    courtesy: re.Pattern[str]  # a trailing "please", "thanks", "grazie"..., never part of an item
    # Replies. {items}, {where}, {name}, {category} are filled in.
    launch: str
    ask_again: str
    help: str
    goodbye: str
    not_understood: str
    nothing_to_add: str
    not_authorized: str
    login_failed: str
    partly_added: str
    not_added: str
    list_not_found: str  # no list has the name said, or the one in FW_LIST_NAME
    create_list: str  # follows list_not_found when the user named the list
    list_not_created: str  # after a "no" to create_list
    list_ambiguous: str  # several lists have it
    no_list: str  # no name is set, and the family has no shopping list
    added: str
    anything_else: str  # follows a reply in a conversation: the microphone stays open
    anything_else_again: str  # if nothing is said after anything_else
    added_in_category: str
    added_in_new_category: str
    # Where the items went: (in a conversation, in a single sentence). A single sentence
    # may end up in Alexa's own shopping list, whose reply is almost the same: naming
    # Family Wall tells them apart.
    to_shopping_list: tuple[str, str]
    to_named_list: tuple[str, str]
    to_new_list: tuple[str, str]
    # The items not added because they are still to buy: (one item, several items)
    already_there: tuple[str, str]  # when nothing was added
    also_there: tuple[str, str]  # after saying what was added
    in_shopping_list: tuple[str, str]  # like to_shopping_list
    in_named_list: tuple[str, str]


ENGLISH = Language(
    code="en",
    conjunction="and",
    # "to the shopping list", "on my list", "to my grocery list"...
    trailing=re.compile(
        r"(?:^|\s+)(?:to|on|onto|in)\s+(?:my\s+|the\s+)?"
        r"(?:(?:family\s*wall\s+)?(?:(?:shopping|grocery)\s+)?list(?:\s+on\s+family\s*wall)?|shopping)\s*$",
        re.IGNORECASE,
    ),
    # "... to the party list", "... on my party shopping list", "... to the list called party".
    # "the" or "my" is needed before the name: "to do" in "to the to do list" is not
    # where the list starts.
    named_list=re.compile(
        r"^(?P<items>.*)(?:^|\s+)(?:to|on|onto|in)\s+(?:my|our|the)\s+"
        r"(?:list\s+(?:called\s+|named\s+)?(?P<name>.+?)"
        r"|(?P<before>.+?)(?:\s+(?:shopping|grocery))?\s+list)"
        r"(?:\s+on\s+family\s*wall)?\s*$",
        re.IGNORECASE,
    ),
    # "... to the dairy category", "... in category dairy", "... under the category home".
    # The items part is greedy, so the last "to"/"in"... starts the category:
    # "cheese on toast to the dairy category".
    category=re.compile(
        r"^(?P<items>.*)(?:^|\s+)(?:in|into|to|under|on)\s+(?:the\s+)?"
        r"(?:category(?:\s+(?P<name>.*?))?|(?P<before>.+?)\s+category)\s*$",
        re.IGNORECASE,
    ),
    article=re.compile(r"^(?:the|a|an|some)\s+", re.IGNORECASE),
    affirmation=re.compile(
        r"^(?:yes|yeah|yep|ok|okay|sure)\b[\s,.!]*(?:(?:add|put|buy)\b\s*)?", re.IGNORECASE
    ),
    # "please", "thanks a lot", "thank you Alexa", also one after the other
    courtesy=re.compile(
        r"(?:(?:^|[\s,.!]+)(?:and\s+)?"
        r"(?:please|(?:thanks|thank\s+you)(?:\s+(?:a\s+lot|so\s+much|very\s+much))?(?:\s+alexa)?))+"
        r"[\s,.!]*$",
        re.IGNORECASE,
    ),
    launch="Tell me what to add to the list, for example: add milk.",
    ask_again="What would you like to add?",
    help=(
        "You can say: add milk and bread. Or: add apples to the fruit category. "
        "I add the items to your Family Wall list."
    ),
    goodbye="Okay, see you soon.",
    not_understood="Sorry, I didn't get that. Try saying: add milk.",
    nothing_to_add="I didn't catch what to add. Try saying: add milk.",
    not_authorized="This skill is not authorized.",
    login_failed="I can't sign in to Family Wall. Check the skill's email and password.",
    partly_added="I only added {items}, then Family Wall returned an error.",
    not_added="I couldn't add {items}. Please try again in a moment.",
    list_not_found="I can't find the {name} list on Family Wall.",
    create_list="Do you want me to create it?",
    list_not_created="Okay, I didn't add anything.",
    list_ambiguous="There is more than one {name} list on Family Wall.",
    no_list="I can't find a shopping list on Family Wall.",
    added="I added {items} {where}.",
    anything_else="Anything else?",
    anything_else_again="Anything else to add? Say for example: add bread. Or: stop.",
    added_in_category="I added {items} {where}, in the {category} category.",
    added_in_new_category="I added {items} {where}, in the new {category} category.",
    to_shopping_list=("to the shopping list", "to the Family Wall shopping list"),
    to_named_list=("to the {name} list", "to the {name} list on Family Wall"),
    to_new_list=("to the new {name} list", "to the new {name} list on Family Wall"),
    # "You have" fits one item and several, also when the item is a plural: "eggs"
    already_there=("You already have {items} {where}.", "You already have {items} {where}."),
    also_there=("You already had {items} on the list.", "You already had {items} on the list."),
    in_shopping_list=("on the shopping list", "on the Family Wall shopping list"),
    in_named_list=("on the {name} list", "on the {name} list on Family Wall"),
)

ITALIAN = Language(
    code="it",
    conjunction="e",
    # "to the shopping list": "alla lista della spesa", "nella mia lista", "in spesa"...
    # Also when it is all that was said, so it never becomes an item itself.
    trailing=re.compile(
        r"(?:^|\s+)(?:alla|nella|sulla|in)\s+(?:mia\s+)?"
        r"(?:lista(?:\s+(?:(?:della\s+)?spesa|(?:degli\s+)?acquisti|shopping))?|spesa)(?:\s+di\s+family\s*wall)?\s*$",
        re.IGNORECASE,
    ),
    # "... to the party list": "... alla lista festa", "... nella mia lista della spesa festa".
    # Not when "e" (and) follows: "latte in lista e pane" is milk and bread.
    named_list=re.compile(
        r"^(?P<items>.*)(?:^|\s+)(?:alla|nella|sulla|in)\s+(?:mia\s+|nostra\s+)?"
        r"lista\s+(?!e\s)(?:della\s+spesa\s+)?(?P<name>.+?)(?:\s+di\s+family\s*wall)?\s*$",
        re.IGNORECASE,
    ),
    # "... to the dairy category": "... nella categoria latticini", "... in categoria casa",
    # "... sotto la categoria frutta"
    category=re.compile(
        r"^(?P<items>.*?)(?:^|\s+)(?:nella|alla|nel|in|sotto(?:\s+la)?|per\s+la)\s+"
        r"categoria(?:\s+(?P<name>.*?))?\s*$",
        re.IGNORECASE,
    ),
    # Articles: the milk ("il latte"), a basin ("una bacinella"), some sugar ("dello
    # zucchero"), the water ("l'acqua"), an orange ("un'arancia")
    article=re.compile(
        r"^(?:(?:il|lo|la|i|gli|le|un|uno|una|del|dello|della|dei|degli|delle)\s+"
        r"|(?:l|un|dell)['’]\s*)",
        re.IGNORECASE,
    ),
    # "yes, add bread" ("sì, aggiungi pane") may reach the item as "sì pane" or
    # "sì aggiungi pane"
    affirmation=re.compile(
        r"^(?:sì|si|ok|okay)\b[\s,.!]*(?:(?:aggiungi|metti|segna|inserisci|compra)\b\s*)?",
        re.IGNORECASE,
    ),
    # "please" ("per favore", "per piacere", "per cortesia"), "thanks" ("grazie",
    # "grazie mille", "molte grazie"), also one after the other
    courtesy=re.compile(
        r"(?:(?:^|[\s,.!]+)(?:e\s+)?"
        r"(?:per\s+(?:favore|piacere|cortesia)"
        r"|(?:(?:molte|tante)\s+)?grazie(?:\s+(?:mille|tante))?(?:\s+alexa)?))+"
        r"[\s,.!]*$",
        re.IGNORECASE,
    ),
    launch="Dimmi cosa aggiungere alla lista, per esempio: aggiungi latte.",
    ask_again="Cosa vuoi aggiungere?",
    help=(
        "Puoi dire: aggiungi latte e pane. Oppure: aggiungi mele nella categoria frutta. "
        "Aggiungo gli articoli alla tua lista di Family Wall."
    ),
    goodbye="Ok, a presto.",
    not_understood="Non ho capito. Prova a dire: aggiungi latte.",
    nothing_to_add="Non ho capito cosa aggiungere. Prova a dire: aggiungi latte.",
    not_authorized="Questa skill non è autorizzata.",
    login_failed="Non riesco ad accedere a Family Wall. Controlla email e password della skill.",
    partly_added="Ho aggiunto solo {items}, poi Family Wall ha dato errore.",
    not_added="Non sono riuscito ad aggiungere {items}. Riprova tra poco.",
    list_not_found="Non trovo la lista {name} su Family Wall.",
    create_list="Vuoi che la crei?",
    list_not_created="Ok, non ho aggiunto niente.",
    list_ambiguous="Su Family Wall ci sono più liste che si chiamano {name}.",
    no_list="Non trovo una lista della spesa su Family Wall.",
    added="Ho aggiunto {items} {where}.",
    anything_else="Vuoi aggiungere altro?",
    anything_else_again="Vuoi aggiungere altro? Dimmi per esempio: aggiungi pane. Oppure: basta.",
    added_in_category="Ho aggiunto {items} {where}, nella categoria {category}.",
    added_in_new_category="Ho aggiunto {items} {where}, nella nuova categoria {category}.",
    to_shopping_list=("alla lista della spesa", "alla lista della spesa di Family Wall"),
    to_named_list=("alla lista {name}", "alla lista {name} di Family Wall"),
    to_new_list=("alla nuova lista {name}", "alla nuova lista {name} di Family Wall"),
    already_there=("{items} è già {where}.", "{items} sono già {where}."),
    also_there=("{items} era già nella lista.", "{items} erano già nella lista."),
    in_shopping_list=("nella lista della spesa", "nella lista della spesa di Family Wall"),
    in_named_list=("nella lista {name}", "nella lista {name} di Family Wall"),
)

LANGUAGES = {lang.code: lang for lang in (ENGLISH, ITALIAN)}


def for_locale(locale: str | None) -> Language:
    """The language of an Alexa locale: Italian for it-*, English for everything else."""
    return LANGUAGES.get((locale or DEFAULT_LOCALE)[:2].lower(), ENGLISH)


def familywall_locale(locale: str | None) -> str:
    """Alexa's "en-GB" is FamilyWall's "en_GB"."""
    return (locale or DEFAULT_LOCALE).replace("-", "_")
