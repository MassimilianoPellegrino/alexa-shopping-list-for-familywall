# FamilyWallAlexa

Alexa skill (it-IT) that adds items to the FamilyWall shopping list.
It runs on the AWS Lambda `FamilyWallAlexa` (Python 3.12, region `eu-north-1`).

FamilyWall has no public API: the skill uses the web app's private calls,
so it may break if FamilyWall changes them.

## Project layout

| Path | What it does |
|---|---|
| `lambda_function.py` | Lambda entry point (`lambda_handler`) and a command line for local testing |
| `familywall_alexa/alexa.py` | Alexa requests: authorization, intents, spoken replies |
| `familywall_alexa/familywall.py` | client for FamilyWall's private API: login, cookies, lists, items |
| `familywall_alexa/speech.py` | "latte, pane e uova" → `["Latte", "Pane", "Uova"]` |
| `familywall_alexa/config.py` | settings from environment variables |
| `tests/` | tests, with a fake FamilyWall server |

Standard library only: the deploy zip is `lambda_function.py` plus the package.

## Tests

The tests run against a small fake FamilyWall server (`tests/fake_familywall.py`)
that reproduces the real behaviour that matters, including the load balancer
cookie that caused the original "NOAUTHENT" bug. They never contact FamilyWall.

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
mypy
pytest
```

The code is fully type-annotated and checked with `mypy --strict`.

## Deploy

GitHub Actions (`.github/workflows/deploy.yml`) runs lint, type check and tests on every push
and pull request. A push to `main` then uploads the code to the Lambda, only if
the tests pass. The AWS credentials are the repository secrets
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, which belong to the IAM user
`github-deploy-familywall`. That user can only update this Lambda's code.

## Environment variables (set on the Lambda, never in the code)

| Variable | Purpose |
|---|---|
| `FW_EMAIL`, `FW_PASSWORD` | FamilyWall credentials |
| `FW_LIST_ID` | target list ID; if missing, the list is looked up by name or type |
| `FW_LIST_NAME` | list name, also used in Alexa's reply |
| `FW_SPLIT_AND` | `true`: "latte e pane" becomes two items |
| `ALEXA_SKILL_ID` | required: accept requests from this skill only |
| `ALEXA_USER_IDS` | required: accept requests from these Alexa users only (comma separated) |

If `ALEXA_SKILL_ID` or `ALEXA_USER_IDS` is missing, the skill rejects every request.
A rejected request logs the caller's userId, which is how you find your own.

## Local testing

First copy the Lambda's variables into `.env` (gitignored, it contains the password):

```
python scripts/pull_env.py
```

Then:

```
python lambda_function.py list
python lambda_function.py add "latte, pane e uova"
```

`lambda_function.py` reads `.env` only when run from a terminal, never on the Lambda.
Note: `add` really adds the items to the FamilyWall list.

## Conventions

Everything in this repository (code, comments, docs, commit messages) is in English.
The only exception is what Alexa says to the user, which is Italian because the skill is it-IT.
