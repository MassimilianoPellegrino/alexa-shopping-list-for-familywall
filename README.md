# Alexa shopping list for FamilyWall

[![Test and deploy](https://github.com/MassimilianoPellegrino/alexa-shopping-list-for-familywall/actions/workflows/deploy.yml/badge.svg)](https://github.com/MassimilianoPellegrino/alexa-shopping-list-for-familywall/actions/workflows/deploy.yml)
[![Coverage](https://github.com/MassimilianoPellegrino/alexa-shopping-list-for-familywall/raw/badges/coverage.svg)](https://github.com/MassimilianoPellegrino/alexa-shopping-list-for-familywall/actions/workflows/deploy.yml)
![Python 3.14](https://img.shields.io/badge/python-3.14-blue)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)
![mypy: strict](https://img.shields.io/badge/mypy-strict-informational)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

An unofficial Alexa skill that adds items to a [FamilyWall](https://www.familywall.com) shopping list by voice.

You say *"Alexa, ask family wall to add milk, bread and eggs"* to an Echo, and a
few moments later **Milk**, **Bread** and **Eggs** appear as three separate items
in the family's shared shopping list, on every phone, each in its aisle category
(*Dairy & Eggs*, *Bakery*...). Alexa confirms with *"I added Milk, Bread and Eggs
to the Family Wall shopping list."*

The skill speaks English and Italian (*"Alexa, chiedi a family wall di aggiungere
latte e pane"*); the code and the docs are in English. It is
self-hosted: you deploy it to your own AWS account, as a private skill on your own
Alexa account, with your own FamilyWall credentials. See [Deploy your own](#deploy-your-own).

> **Unofficial project.** It is not affiliated with, endorsed by or supported by
> FamilyWall (Family & Co., In Tandem Families) or Amazon. FamilyWall and Alexa are
> trademarks of their respective owners.
>
> FamilyWall has no public API: this skill uses the calls of FamilyWall's own web
> app, logging in with the client identification the web app publishes, and FamilyWall's [Terms of Use](https://www.familywall.com/terms.html)
> restrict automated access to the service. Read them before deploying. FamilyWall
> can change those calls at any time, or suspend an account that uses them. Use it
> only with your own account, at your own risk.

## How it works

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Alexa as Alexa service
    participant Lambda as AWS Lambda
    participant FW as FamilyWall API

    User->>Alexa: "add milk and bread"
    Alexa->>Lambda: IntentRequest (JSON)<br/>AddItemIntent, item = "milk and bread"
    Lambda->>Lambda: check skill ID and user ID<br/>split into ["Milk", "Bread"]
    Lambda->>FW: log in (access token)
    Lambda->>FW: find the shopping list (cached)
    Lambda->>FW: categories and past items (only changes once warm)
    Lambda->>FW: catalogue of suggestions (cached)
    loop each item not in the list yet
        Lambda->>FW: create task, in its usual or suggested category
    end
    Lambda-->>Alexa: "I added Milk and Bread to the Family Wall shopping list."
    Alexa-->>User: spoken reply
```

1. **Alexa** turns speech into an intent using the skill's interaction model, and
   calls the Lambda with a JSON request.
2. **The Lambda** accepts the request only if it comes from this skill and from an
   allowed Alexa account, then splits the sentence into items.
3. **The FamilyWall client** logs in, picks the target list and creates one task per
   item, in the category the user named, or where the family put that item last
   time, or the one FamilyWall's catalogue suggests.
   A typical request, login included, takes about a second, well within
   the 8 seconds Alexa allows.
4. **Alexa** speaks the reply, which says exactly what was added, also when
   FamilyWall fails halfway through.

## Features

- **English and Italian.** Each request carries its locale (en-US, en-GB, it-IT...):
  the parsing, the replies and FamilyWall's suggestions and categories follow it,
  so *"yogurt to the dairy category"* lands in *Dairy & Eggs* and *"yogurt nella
  categoria latticini"* in *Latte & Formaggi*.
- **Several items per sentence.** Commas and the word *and* / *e* split items;
  duplicates are dropped and a trailing *"to my shopping list"* / *"alla lista
  della spesa"* is ignored. A leading article goes too: *"the milk and a banana"*
  (*"il latte e una banana"*) adds *Milk* and *Banana*, so they match
  FamilyWall's catalogue and the family's history. So do polite words at the end:
  *"milk, please"* (*"latte, grazie"*) adds just *Milk*. Splitting on *and* / *e* can be
  turned off for items like *"salt and pepper"*.
- **No duplicates.** An item still to buy is not added again, and Alexa says so:
  *"I added Bread to the Family Wall shopping list. You already had Milk on the
  list."* Only the same name counts, whatever the capitals and accents. Once ticked
  off, an item can be added again.
- **The family's real shopping list.** By default items go to FamilyWall's built-in
  shopping list, not just to whichever shopping list comes first.
- **Automatic categories.** Each item goes to the category FamilyWall's own app
  suggests for it, as when typing it in the app. First comes the family's own
  history: an item goes where it was the last time it was added, so *Birthday
  candles* land in the family's own *Party* category if that is where they went
  before. Then FamilyWall's catalogue of common items: *Milk* lands in
  *Dairy & Eggs*. Items neither knows stay uncategorized.
- **Categories by voice.** *"add soap and sponges to the household category"*
  (*"aggiungi detersivo e spugne nella categoria casa"*) puts both items in
  *Household* (*Casa*). The spoken name is matched against the existing categories,
  built-in and the family's own: the same name, the same words up to plurals
  (*"vegetables and fruit"* → *Fruits & Vegetables*), every word said found in the
  name (*"seafood"* → *Fish & Seafood*), or a near miss of the speech recognizer
  (*"beverges"*). Then the same rules run on everyday synonyms of the built-in
  categories (*"cleaning"* → *Household*, *"drinks"* → *Beverages*). Only when
  nothing matches is a new category created, and Alexa says so (*"in the new Gifts
  category"*).
- **Lists by voice.** *"add candles to the party list"* (*"aggiungi candele alla lista
  festa"*) picks another list for that request. The word *list* (*lista*) is needed.
  The spoken name is matched with the same rules as a category, but in the wrong list
  the family wouldn't see the item. So if several lists fit, nothing is added, and if
  none does, Alexa asks first: *"I can't find the Party list on Family Wall. Do you want
  me to create it?"* A *yes* creates a shopping list for the whole family and adds the
  items to it.
- **One sentence or a conversation.** *"Alexa, ask family wall to add milk"* or
  *"Alexa, open family wall and add milk"* (*"Alexa, avvia family wall e
  aggiungi latte"*) adds and ends. The confirmation names Family Wall: one that
  doesn't comes from Alexa's own shopping list. With several items, say *and*
  (*e*) clearly: if Alexa misses it, two items arrive as one. *"Alexa, open
  family wall"* opens a conversation: after each addition Alexa asks *"Anything
  else?"* (*"Vuoi aggiungere altro?"*) and keeps listening, so the next *"add
  bread"* needs neither *Alexa* nor the skill's name, until the user says *no*
  or *stop*. Answering *"yes, add bread"* (*"sì, aggiungi pane"*) adds the bread
  at once.
- **Honest replies.** Wrong credentials, a list that can't be found, FamilyWall being
  down and partial failures each get their own spoken message (*"I only added Milk,
  then Family Wall returned an error."*).
- **Resilient session handling.** An expired FamilyWall session is renewed once,
  transparently.
- **Fail-closed access control.** Requests are rejected unless both the skill ID and
  the caller's Alexa user ID match the configuration.
- **No dependencies.** Standard library only: nothing to install on the Lambda.

## Design decisions

| Decision | Why |
|---|---|
| Raw Alexa JSON, no ASK SDK | One intent and a few built-ins don't need a framework; the request and response formats stay visible in the code. |
| Standard library only | Smaller deploy package, faster cold start, no supply chain to maintain. |
| The web app's calls, not FamilyWall's MCP server | FamilyWall's [MCP server](https://support.familywall.com/en/support/solutions/articles/47001308120-use-familywall-in-your-ai-assistant) adds items and picks their category, but the category can't be named (*"to the household category"*), and someone has to sign in again every 90 days, or the skill stops working. |
| The web app's client identification, read at every login | FamilyWall only gives an access token to a client it knows. The web app's identification is public, in its [configuration script](https://www.familywall.com/config/fiz_config.js): reading it there keeps a copy out of this repository and picks up a new value by itself. Every request still names this skill in its `User-Agent`. |
| One session while the Lambda is warm | The access token lasts a day, much longer than a Lambda stays warm. Requests close together, as in a conversation, log in once; if FamilyWall refuses the token, the skill logs in again. |
| Reads made at the same time, on connections kept open | Most of a request goes waiting for FamilyWall. Lists, past items, categories and suggestions don't depend on each other, so they are asked for together. The connections are opened while the Lambda starts, when it has much more CPU than while it answers. The log says how long each call took. Items are created one by one: if one fails, the reply says which ones were added. A call that gets no answer is not repeated: FamilyWall may have carried it out, and the item would be added twice. |
| Past items and categories synced, not refetched | The family's whole history is a few hundred kilobytes. A warm Lambda keeps it and asks FamilyWall only for what changed since its last sync token, like the app does. |
| Categories named with the word *category* / *categoria* only | *"milk in a bottle"* or *"latte in polvere"* must stay an item; only *"to the … category"* / *"nella categoria …"* names a category. |
| One table per language | Parsing rules and replies for each language live together in `languages.py`; adding a language means one more entry there, an interaction model and its synonyms. |
| Duplicates by exact name only | A missed duplicate costs a line in the list, a wrong one an item nobody buys: up to plurals, *pesca* (peach) and *pesce* (fish) would be the same. If FamilyWall can't say what is in the list, items are added anyway. |
| Conservative automatic categories | An item gets a category only if its name matches a past item or a suggestion, exactly or up to plurals when that is unambiguous (*Pesce* and *Pesca* differ): a wrong aisle is worse than none. Past items count only in categories the user can still pick, and the newest one wins. |
| Matching by word stems, plus a synonym table | Lowercase, no accents, final vowels cut: predictable and dependency-free. Meaning comes from a hand-written synonym list per built-in category, tried only after the real names, so the family's own categories always win. A test checks that every synonym leads back to its own category. |
| No AI model for matching | It would understand any word, but at a cost per request, extra latency and an API key in the Lambda, for a dozen categories. |
| Fail closed on missing configuration | A forgotten setting must lock the skill, not open it. A rejected request logs the caller's user ID, which is how the owner finds the value to allow. |
| Settings read at call time | The same code reads the Lambda's environment in production and a local `.env` file from the command line, and tests can change settings per test. |

## Project layout

| Path | What it does |
|---|---|
| `src/lambda_function.py` | Lambda entry point (`lambda_handler`) and a command line for local testing |
| `src/app/alexa.py` | Alexa requests: authorization, intents, spoken replies |
| `src/app/familywall.py` | Client for FamilyWall's private API: login, lists, categories, suggestions, items |
| `src/app/categories.py` | Matching spoken names to categories and to FamilyWall's suggestions |
| `src/app/synonyms.py` | Everyday names of FamilyWall's built-in categories, English and Italian |
| `src/app/speech.py` | `"milk and bread to the breakfast category"` → `["Milk", "Bread"]`, `"Breakfast"` |
| `src/app/languages.py` | Per-language parsing rules and spoken replies: English and Italian |
| `src/app/config.py` | Settings from environment variables |
| `skill-package/` | The skill's interaction models (en-US, en-GB, it-IT): invocation name, intents, sample sentences |
| `template.yaml` | AWS SAM template: function, execution role, Alexa permission, log group |
| `tests/` | Tests, with a fake FamilyWall server |
| `scripts/pull_env.py` | Copies the Lambda's settings into a local `.env` file |
| `scripts/stop_phrases.py` | Writes every way to end a conversation (*"no thanks, that's all"*, *"no, basta grazie"*) into the interaction models |
| `.github/workflows/deploy.yml` | Lint, formatting, type check, template validation, tests and deploy |
| `.pre-commit-config.yaml` | Formatting and checks that run on every commit |
| `.github/dependabot.yml` | Weekly update pull requests for actions, hooks and development tools |

Everything in `src/`, and nothing else, is deployed to the Lambda.

## Testing

The tests never contact FamilyWall. `tests/fake_familywall.py` is a small HTTP
server, started inside the test run, that speaks the same protocol as the real API
and reproduces the behaviour that matters: the login and its access token,
expired sessions, lost connections, HTML error pages, HTTP errors and rejected items. It also serves lists, category suggestions, categories and past items
shaped like the real ones, built-in categories in several languages and
incremental sync tokens included.

The suite covers speech parsing, category matching, access control, the FamilyWall
client, list selection, the Alexa handler end to end and the command line. It runs
in a few seconds.

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pre-commit install              # once: format and check on every commit
ruff check .
ruff format --check .
mypy
cfn-lint template.yaml
pytest
pytest --cov                    # the same, with the coverage of src/ per file
```

The code is fully type-annotated and checked with `mypy --strict`. The tests are
type-checked too, without the annotations. `ruff` runs with the pycodestyle,
pyflakes, import-order, bugbear, pyupgrade and bandit rule sets.

The code is formatted with `ruff format`, so a diff shows only real changes, never
spacing or line breaks. After `pre-commit install`, every `git commit` formats and
fixes the files being committed, and also checks for trailing whitespace, broken
YAML, JSON or TOML, large files and keys pasted by mistake (see
`.pre-commit-config.yaml`). If a hook changes a file, the commit stops: look at the
change, `git add` it and commit again. CI checks the formatting too. Commits made
directly on `main` are refused: work on a branch and open a pull request. The commit
that first formatted the code is listed in `.git-blame-ignore-revs`, so blame
views show who really wrote each line.

## CI/CD

GitHub Actions runs lint, formatting check, type check, template validation and tests
on every pull request, again at each push to it, and on every push to `main`, except
one that only changes documentation (Markdown files and the license). Changes reach
`main` through pull requests, so they are checked before the merge. A push to
`main`, such as a merge, then deploys, only if they pass and only if
something in `src/` (or the workflow itself) changed since the last successful run
on `main`: a commit that touches only tests leaves the Lambda alone, and after a
failed deploy the next push deploys again what never reached the Lambda. The deploy zips `src/` and uploads it with
`aws lambda update-function-code`; a manual run from the Actions tab always deploys.

The coverage badge needs no external service. On every push to `main` CI measures
the coverage of `src/`, draws the badge with `scripts/coverage_badge.py` and
force-pushes it as the only file of the `badges` branch, which the README shows.
That job is the only one allowed to write to the repository.

The deploy targets the function named by the repository variables, so a fork only
runs the checks until it is configured (see step 6 of [Deploy your own](#deploy-your-own)).

## Deploy your own

You need an [Amazon developer account](https://developer.amazon.com/alexa/console/ask)
(the same Amazon account as your Echo), an AWS account and a FamilyWall account.
Running it stays within the AWS free tier: a few requests a day, under a second each.

The simplest place to run the commands below is **AWS CloudShell**, the terminal
built into the AWS console (the `>_` icon in the top bar): the AWS CLI and the SAM
CLI are already there, and it uses your console login, so there are no
access keys to create. Upload a zip of this repository with **Actions → Upload
file** (or `git clone` it), unzip it and `cd` into it. Locally you need the
[AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
and the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
instead; Python 3.14 only if you also want to run the tests.

**1. Create the skill.** In the [Alexa Developer Console](https://developer.amazon.com/alexa/console/ask),
create a skill: primary locale **English (US)** / **English (UK)** or **Italian
(IT)**, a **Custom** model, hosting **Provision your own**, starting from scratch.
Open **Build → Interaction Model → JSON Editor**, paste the model of that language
from [`skill-package/interactionModels/custom/`](skill-package/interactionModels/custom/)
(`en-US.json`, `en-GB.json` or `it-IT.json`), then **Save** and **Build**. For a
second language, add it from the language menu at the top of the **Build** tab and
paste its model the same way: the same backend serves every language. The
invocation name is `family wall`; change `invocationName` before saving if you want
another one. Copy the skill ID from the skills list (**Copy Skill ID**).

**2. Deploy the backend.** From the repository folder:

```
sam deploy --guided
```

There is nothing to build first: the function uses only Python's standard library,
so SAM uploads `src/` as it is.

The guided deploy asks for a stack name (for example `alexa-shopping-list-for-familywall`), the region
and the template's parameters: your skill ID and your FamilyWall email and password.
The password is not shown while you type or paste it; press Enter once. Leave
`AlexaUserIds` empty for now, and accept the defaults for the rest (answer `y` to
the confirmation questions, including **Deploy this changeset?**). Any region works;
`eu-west-1` (Ireland) is the one Alexa recommends for Europe. Some new AWS accounts
may only use the region they were created in: if the deploy fails with
`explicit deny in a service control policy`, run it again with that region. SAM
also creates a small S3 bucket of its own, where it uploads the code. At the end it prints
`FunctionArn`.

**3. Connect the skill.** In the Developer Console: **Build → Endpoint → AWS Lambda
ARN**, paste `FunctionArn` in **Default Region**, then **Save**.

**4. Allow yourself.** In the **Test** tab, switch testing from **Off** to
**Development**, then type *"open family wall"* (in Italian *"apri family wall"*, or
your invocation name). The skill answers *"This skill is not authorized"*
(*"Questa skill non è autorizzata"*): that is the fail-closed check, since no user
is allowed yet. Your Alexa user ID is now in the logs:

```
aws logs tail /aws/lambda/alexa-shopping-list-for-familywall --since 10m
```

The rejected request's line ends with `userId amzn1.ask.account....)`: copy that ID,
without the closing parenthesis (it is long, and different for every skill). Run `sam deploy --guided` again: it
proposes your previous answers, so press Enter to keep them, paste the ID as
`AlexaUserIds` (several IDs: comma separated), and enter the password again: SAM
does not save it. Then ask *"ask family wall to add milk"* (*"chiedi a family wall
di aggiungere latte"*) in the **Test** tab: Alexa confirms, and the item appears in
FamilyWall.

**5. Use it.** The skill now works on every Echo of your Amazon account:
*"Alexa, ask family wall to add milk and bread"*, *"Alexa, chiedi a family wall di
aggiungere latte e pane"*, or *"Alexa, open family wall"* and then one item after
another. It stays a private
development skill: there is nothing to publish. Items go to FamilyWall's built-in
shopping list; to use another one, set `FamilyWallListName` to its exact name.

**6. Optional: deploy on every push.** In your fork, create an IAM user that may only
update this function:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["lambda:UpdateFunctionCode", "lambda:GetFunctionConfiguration"],
    "Resource": "arn:aws:lambda:<region>:<account-id>:function:alexa-shopping-list-for-familywall"
  }]
}
```

Then, in the fork's **Settings → Secrets and variables → Actions**, add the variables
`AWS_REGION` and `LAMBDA_FUNCTION_NAME`. In **Settings → Environments**, create
`production`, allow only the `main` branch to deploy to it, and add that user's access
key as its secrets `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. To change settings later, run
`sam deploy --guided` again, or edit the function's environment variables in the
Lambda console.

**Uninstall.** Run `sam delete` from the same folder, which removes the function,
its role, its permission and its logs, and delete the skill in the Developer
Console. SAM's own bucket stays: to remove it too, empty it in the S3 console, then
delete the `aws-sam-cli-managed-default` stack in the CloudFormation console.

## Configuration

Settings are environment variables on the Lambda, never in the code. With the SAM
template they come from its parameters, except `FW_BASE_URL`, which it leaves unset.

| Variable | Purpose |
|---|---|
| `FW_EMAIL`, `FW_PASSWORD` | FamilyWall credentials (required) |
| `ALEXA_SKILL_ID` | accept requests from this skill only (required) |
| `ALEXA_USER_IDS` | accept requests from these Alexa users only, comma separated (required) |
| `FW_LIST_NAME` | exact name of the list to use when the sentence names none, whatever the capitals; default: the built-in shopping list. If no list, or more than one, has that name, nothing is added and Alexa says why |
| `FW_SPLIT_AND` | `true` (default): "milk and bread" becomes two items |
| `FW_BASE_URL` | FamilyWall API address; default `https://api.familywall.com` |

If `ALEXA_SKILL_ID` or `ALEXA_USER_IDS` is missing, the skill rejects every request.

## Security

- **Least privilege everywhere.** The Lambda's execution role can only write
  logs; the SAM template creates it that way. The CI deploy uses an IAM user whose
  only permissions are updating this function's code and reading its configuration.
- **From outside the AWS account, only Alexa can invoke the function**, and only for
  this skill: the Lambda's resource policy names the skill ID, and the code checks it
  again. There is no public URL.
- **Secrets stay out of the repository.** Credentials live in the Lambda's
  environment, the deploy key in a GitHub environment that only `main` can use; `.env`, `samconfig.toml` and SAM's
  build folder are git-ignored, and the password is a `NoEcho` template parameter.
- **Supply chain.** Every GitHub Action and pre-commit hook is pinned to a full
  commit SHA, and the repository rejects actions that are not; Dependabot proposes
  the updates. The deployed code has no third-party packages. Checkouts in CI drop
  the GitHub token once the code is fetched.
- **FamilyWall's access token is never stored.** It stays in the Lambda's memory, and
  is gone when AWS shuts the Lambda down.
- **Logs** contain no credentials or tokens and expire after 90 days.

What to keep in mind when you deploy it:

- **Your FamilyWall password is a Lambda environment variable.** AWS encrypts it at
  rest, but anyone who can read the function's configuration in your AWS account can
  see it. Keep that account to yourself, with multi-factor sign-in.
- **The deploy key can change the function's code**, and code running in the
  function can read that variable. Treat the `AWS_ACCESS_KEY_ID` and
  `AWS_SECRET_ACCESS_KEY` secrets like the password itself, and delete the IAM
  user's key if you stop deploying from GitHub.
- **`scripts/pull_env.py` writes the password to disk.** The `.env` it creates holds
  your FamilyWall password in plain text, so local tests need no typing. It is
  git-ignored; don't share it or the project folder with it inside, and delete it
  when you no longer test locally.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Running it locally

Copy the Lambda's settings into `.env` (requires the AWS CLI with read access to
the function; add `--function NAME` or `--region REGION` if yours differ):

```
python scripts/pull_env.py
```

Then talk to the real FamilyWall from the terminal:

```
python src/lambda_function.py list                              # your lists, with type and ID
python src/lambda_function.py items                             # what is still to buy, with its category
python src/lambda_function.py categories                        # the categories that can be named
python src/lambda_function.py add "milk, bread and eggs"        # really adds the items
python src/lambda_function.py add "latte, pane e uova" it-IT    # the same, in Italian
python src/lambda_function.py move "soap" "household"           # moves an item still to buy to a category
python src/lambda_function.py rename "soap" "Hand soap"         # renames an item still to buy
python src/lambda_function.py delete "soap"                     # deletes an item still to buy, after asking
```

Without a locale, the commands use English (`en-US`), as does a request whose
language the skill doesn't speak.

`.env` is read only from the command line, never on the Lambda. It contains your
FamilyWall password in plain text: see [Security](#security).

## Limitations

- **FamilyWall has no public API.** The client uses the web app's private calls
  (see the community notes at [ryanhunt/familywall-api](https://github.com/ryanhunt/familywall-api)),
  so a change on FamilyWall's side can break it.
- **Unofficial.** See the notice at the top: FamilyWall's Terms of Use restrict
  automated access, and the skill can stop working, or put your account at risk,
  if FamilyWall objects.
- **One household per deployment.** One FamilyWall account and one list for each
  deployed skill.
- **English and Italian only.** Other languages need their own entry in
  `languages.py`, an interaction model and synonyms.
- **The skill must be named.** Since July 2024 Alexa no longer lets skills receive
  what is said to Alexa's own shopping list, so a sentence must mention the skill
  (*"ask family wall…"*, *"open family wall and…"*, *"chiedi a family wall…"*,
  *"avvia family wall e…"*) or open it first.
- **One-way.** The skill adds items; it does not read the list or remove items.
- **FamilyWall's own to-do list can't be named.** FamilyWall gives its built-in lists
  internal names, so only the lists the family created can be picked by voice.
- **Categories are for shopping lists.** On a list of another type items are added
  without a category.

## License

[MIT](LICENSE). The license covers this project's code only: FamilyWall's service,
data and trademarks belong to their owners.

If you represent FamilyWall and would like something changed or removed, please
open an issue: it will be handled promptly.

## Conventions

Everything in this repository (code, comments, docs, commit messages) is in English.
The only exception is what Alexa says to the user, in each language the skill speaks
(`src/app/languages.py`).
