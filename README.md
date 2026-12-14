# FamilyWallAlexa

[![Test and deploy](https://github.com/MassimilianoPellegrino/FamilyWallAlexa/actions/workflows/deploy.yml/badge.svg)](https://github.com/MassimilianoPellegrino/FamilyWallAlexa/actions/workflows/deploy.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)
![mypy: strict](https://img.shields.io/badge/mypy-strict-informational)

An Alexa skill that adds items to a [FamilyWall](https://www.familywall.com) shopping list by voice.

You say *"aggiungi latte, pane e uova"* to an Echo, and a few moments later
**Latte**, **Pane** and **Uova** appear as three separate items in the family's
shared shopping list, on every phone. Alexa confirms with
*"Ho aggiunto Latte, Pane e Uova alla lista Spesa."*

The skill is Italian (it-IT); the code and the docs are in English.

## How it works

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Alexa as Alexa service
    participant Lambda as AWS Lambda<br/>FamilyWallAlexa
    participant FW as FamilyWall API

    User->>Alexa: "aggiungi latte e pane"
    Alexa->>Lambda: IntentRequest (JSON)<br/>AddItemIntent, item = "latte e pane"
    Lambda->>Lambda: check skill ID and user ID<br/>split into ["Latte", "Pane"]
    Lambda->>FW: log in (session cookies + CSRF token)
    Lambda->>FW: find the shopping list (cached)
    loop each item
        Lambda->>FW: create task
    end
    Lambda-->>Alexa: "Ho aggiunto Latte e Pane alla lista Spesa."
    Alexa-->>User: spoken reply
```

1. **Alexa** turns speech into an intent using the skill's interaction model, and
   calls the Lambda with a JSON request.
2. **The Lambda** accepts the request only if it comes from this skill and from an
   allowed Alexa account, then splits the sentence into items.
3. **The FamilyWall client** logs in, picks the target list and creates one task per
   item. A typical request, login included, takes about half a second, well within
   the 8 seconds Alexa allows.
4. **Alexa** speaks the reply, which says exactly what was added, also when
   FamilyWall fails halfway through.

## Features

- **Several items per sentence.** Commas and the word *e* ("and") split items;
  duplicates are dropped and a trailing *"alla lista della spesa"* is ignored.
  Splitting on *e* can be turned off for items like *"sale e pepe"*.
- **Honest replies.** Wrong credentials, FamilyWall being down and partial failures
  each get their own spoken message (*"Ho aggiunto solo Latte, poi Family Wall ha
  dato errore."*).
- **Resilient session handling.** Every request starts a fresh FamilyWall session;
  an expired session is renewed once, transparently.
- **Fail-closed access control.** Requests are rejected unless both the skill ID and
  the caller's Alexa user ID match the configuration.
- **No dependencies.** Standard library only: nothing to install on the Lambda.

## Design decisions

| Decision | Why |
|---|---|
| Raw Alexa JSON, no ASK SDK | One intent and a few built-ins don't need a framework; the request and response formats stay visible in the code. |
| Standard library only | Smaller deploy package, faster cold start, no supply chain to maintain. |
| A cookie jar for every FamilyWall cookie | FamilyWall sits behind an AWS load balancer that routes requests by its `AWSALB` cookie: only the node that handled the login knows the session. |
| A fresh session on every request | Alexa requests are minutes or days apart; a clean login is simpler and more predictable than reviving an old session. The resolved list ID is still cached while the Lambda is warm. |
| Fail closed on missing configuration | A forgotten setting must lock the skill, not open it. A rejected request logs the caller's user ID, which is how the owner finds the value to allow. |
| Settings read at call time | The same code reads the Lambda's environment in production and a local `.env` file from the command line, and tests can change settings per test. |

## Project layout

| Path | What it does |
|---|---|
| `lambda_function.py` | Lambda entry point (`lambda_handler`) and a command line for local testing |
| `familywall_alexa/alexa.py` | Alexa requests: authorization, intents, spoken replies |
| `familywall_alexa/familywall.py` | Client for FamilyWall's private API: login, cookies, lists, items |
| `familywall_alexa/speech.py` | `"latte, pane e uova"` → `["Latte", "Pane", "Uova"]` |
| `familywall_alexa/config.py` | Settings from environment variables |
| `tests/` | Tests, with a fake FamilyWall server |
| `scripts/pull_env.py` | Copies the Lambda's settings into a local `.env` file |
| `.github/workflows/deploy.yml` | Lint, type check, tests and deploy |

## Testing

The tests never contact FamilyWall. `tests/fake_familywall.py` is a small HTTP
server, started inside the test run, that speaks the same protocol as the real API
and reproduces the behaviour that matters: login cookies and CSRF token, the load
balancer node check, expired sessions, HTML error pages, HTTP errors and rejected
items.

The suite covers speech parsing, access control, the FamilyWall client, list
selection, the Alexa handler end to end and the command line. It runs in about a
second.

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
mypy
pytest
```

The code is fully type-annotated and checked with `mypy --strict`; `ruff` runs
with the pycodestyle, pyflakes, import-order, bugbear, pyupgrade and bandit rule sets.

## CI/CD

GitHub Actions runs lint, type check and tests on every push and pull request.
A push to `main` then deploys, only if they pass and only if a file that goes into
the Lambda changed (`lambda_function.py`, the `familywall_alexa` package, or the
workflow that builds the zip): a commit that touches only docs or tests leaves the
Lambda alone. The deploy zips `lambda_function.py` with the package and uploads it
with `aws lambda update-function-code`; a manual run from the Actions tab always
deploys. The Lambda's code changes only through this pipeline.

## Configuration

Settings are environment variables on the Lambda, never in the code.

| Variable | Purpose |
|---|---|
| `FW_EMAIL`, `FW_PASSWORD` | FamilyWall credentials (required) |
| `ALEXA_SKILL_ID` | accept requests from this skill only (required) |
| `ALEXA_USER_IDS` | accept requests from these Alexa users only, comma separated (required) |
| `FW_LIST_ID` | target list ID; if missing, the list is looked up |
| `FW_LIST_NAME` | list name, also spoken in the reply; default: the first shopping list |
| `FW_SPLIT_AND` | `true` (default): "latte e pane" becomes two items |
| `FW_BASE_URL` | FamilyWall API address; default `https://api.familywall.com` |

If `ALEXA_SKILL_ID` or `ALEXA_USER_IDS` is missing, the skill rejects every request.

## Security

- **Least privilege everywhere.** The Lambda's execution role can only write its own
  logs. The deploy uses an IAM user whose only permissions are updating this
  function's code and reading its configuration.
- **From outside the AWS account, only Alexa can invoke the function**, and only for
  this skill: the Lambda's resource policy names the skill ID, and the code checks it
  again. There is no public URL.
- **Secrets stay out of the repository.** Credentials live in the Lambda's
  environment and in GitHub encrypted secrets; `.env` is git-ignored.
- **Supply chain.** Every GitHub Action is pinned to a full commit SHA, and the
  repository rejects actions that are not. The deployed code has no third-party
  packages.
- **No long-lived FamilyWall tokens.** The login asks for a session only, not a
  "remember me" token.
- **Logs** contain no credentials or tokens and expire after 90 days.

## Running it locally

Copy the Lambda's settings into `.env` (requires the AWS CLI with read access):

```
python scripts/pull_env.py
```

Then talk to the real FamilyWall from the terminal:

```
python lambda_function.py list                       # your lists, with type and ID
python lambda_function.py add "latte, pane e uova"   # really adds the items
```

`.env` is read only from the command line, never on the Lambda.

## Limitations

- **FamilyWall has no public API.** The client uses the web app's private calls
  (see the community notes at [ryanhunt/familywall-api](https://github.com/ryanhunt/familywall-api)),
  so a change on FamilyWall's side can break it.
- **Personal project.** It is not affiliated with or endorsed by FamilyWall, and it
  is built for one household: one FamilyWall account, one list, Italian only.
- **One-way.** The skill adds items; it does not read the list or remove items.

## Conventions

Everything in this repository (code, comments, docs, commit messages) is in English.
The only exception is what Alexa says to the user, which is Italian because the skill is it-IT.
