"""AWS Lambda entry point of the Alexa skill for FamilyWall, and a command line for testing.

Lambda handler: lambda_function.lambda_handler (Python 3.14). The deploy package
is the src/ folder: this file and the app package, standard library only.

Environment variables:
  FW_EMAIL, FW_PASSWORD   FamilyWall credentials (required)
  FW_LIST_NAME            exact list name (optional; default: the family's
                          built-in shopping list)
  ALEXA_SKILL_ID          amzn1.ask.skill.... (required: other skills are rejected)
  ALEXA_USER_IDS          allowed Alexa userIds, comma separated (required;
                          rejected requests log the caller's userId)
  FW_SPLIT_AND            "true" (default): "milk and bread" -> two items
  FW_BASE_URL             default https://api.familywall.com

Command line usage, to test without Alexa (reads .env from the repository root,
see scripts/pull_env.py):
  python src/lambda_function.py list
  python src/lambda_function.py items
  python src/lambda_function.py categories [LOCALE]
  python src/lambda_function.py add "milk, bread and eggs" [LOCALE]
  python src/lambda_function.py add "soap to the household category"
  python src/lambda_function.py add "candles to the party list"
  python src/lambda_function.py add "latte, pane e uova" it-IT
  python src/lambda_function.py move "soap" "household" [LOCALE]
  python src/lambda_function.py rename "soap" "Hand soap"
  python src/lambda_function.py delete "soap"
LOCALE is an Alexa locale, en-US by default.
"""

import logging
import os
import sys
from typing import Any

from app import alexa, familywall
from app.config import env
from app.languages import DEFAULT_LOCALE, familywall_locale, for_locale
from app.speech import parse_request

# The Lambda runtime's root logger would hide INFO messages.
logging.getLogger().setLevel(logging.INFO)

if env("AWS_LAMBDA_FUNCTION_NAME"):  # set by AWS: this is a Lambda that is starting
    familywall.prepare()


def lambda_handler(event: dict[str, Any], context: object = None) -> dict[str, Any]:
    return alexa.handle(event)


def _load_dotenv(path: str) -> None:
    """Local testing only: read KEY=value lines from .env (see scripts/pull_env.py).

    Variables already set in the environment take precedence.
    """
    try:
        with open(path, encoding="utf-8-sig") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())
    except FileNotFoundError:
        pass


def _confirmed(question: str) -> bool:
    """Ask on the terminal. Anything but "y" is a no, and so is having no one to ask."""
    try:
        return input(question + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def main(argv: list[str]) -> int:
    command = argv[0] if argv else ""
    if command == "list":
        for lst in familywall.get_lists():
            print("%-14s %-30s %s" % (lst.get("taskListType"), lst.get("name"), lst.get("metaId")))
        return 0
    if command == "items":
        to_buy = familywall.get_open_items()
        width = max((len(text) for text, _ in to_buy), default=0)
        for text, category_name in to_buy:
            print("%-*s  %s" % (width, text, category_name or "-"))
        return 0
    if command == "categories":
        locale = argv[1] if len(argv) > 1 else DEFAULT_LOCALE
        for cat in familywall.get_categories(familywall_locale(locale)):
            print("%-30s %s" % (cat.name, cat.id))
        return 0
    if command == "add" and len(argv) > 1:
        locale = argv[2] if len(argv) > 2 else DEFAULT_LOCALE
        items, category, list_name = parse_request(argv[1], for_locale(locale))
        print("Items:", items, "| category:", category, "| list:", list_name)
        result = familywall.add_items(items, familywall_locale(locale), category, list_name)
        print("Added to '%s': %s" % (result.list_name or "the shopping list", result.added))
        if result.already_there:
            print("Already in the list:", result.already_there)
        if result.category:
            print("Category: %s%s" % (result.category, " (new)" if result.category_created else ""))
        return 0
    if command == "move" and len(argv) > 2:
        locale = argv[3] if len(argv) > 3 else DEFAULT_LOCALE
        try:
            item, moved_to = familywall.move_item(argv[1], argv[2], familywall_locale(locale))
        except familywall.FamilyWallError as exc:
            print("Not moved: %s" % exc, file=sys.stderr)
            return 1
        print("Moved '%s' to '%s'" % (item, moved_to))
        return 0
    if command == "rename" and len(argv) > 2:
        try:
            old_name, new_name = familywall.rename_item(argv[1], argv[2])
        except familywall.FamilyWallError as exc:
            print("Not renamed: %s" % exc, file=sys.stderr)
            return 1
        print("Renamed '%s' to '%s'" % (old_name, new_name))
        return 0
    if command == "delete" and len(argv) > 1:
        try:
            item_id, item = familywall.find_item(argv[1])
            if not _confirmed("Delete '%s' for good?" % item):
                print("Nothing deleted")
                return 1
            familywall.delete_item(item_id)
        except familywall.FamilyWallError as exc:
            print("Not deleted: %s" % exc, file=sys.stderr)
            return 1
        print("Deleted '%s'" % item)
        return 0
    print(__doc__)
    return 1 if command else 0


if __name__ == "__main__":
    # .env sits at the repository root, one level above src/.
    _load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main(sys.argv[1:]))
