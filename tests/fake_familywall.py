"""A small in-process fake of the FamilyWall web API, for tests.

It speaks the same protocol the skill uses (form-encoded POST to /api/<call>,
JSON answers wrapped in "a00") and reproduces the behaviour that matters:

- the web app's configuration script holds its public client identification;
- log2generateaccesstokenbypassword needs that identification and the
  credentials, and returns an access token;
- every other call needs the token in the Authorization header. Without a valid
  one it answers HTTP 401 with an empty body, as the real service does.

It also serves the shopping data the skill reads: the family's lists (one of
them the built-in shopping list, with a systemId), FamilyWall's catalogue of
suggested categories per item, the categories (built-in ones in every
language, plus the family's own) and the family's past items. Ids follow the
real "type/<family>_<n>" form. Tasks and categories are served like the real
sync calls: everything without a syncToken, only the changes with one.
"""

import gzip
import itertools
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLIENT_ID = "Basic d2ViOmNsaWVudA=="
LOGIN = "log2generateaccesstokenbypassword"
FAMILY = "42"


def _category(number, name, locale=None):
    cat = {"metaId": "taskCategory/%s_%s" % (FAMILY, number), "name": name, "taskListType": "SHOPPING_LIST"}
    if locale:  # built-in categories have a language, the family's own have none
        cat.update(locale=locale, systemCategoryId=str(number))
    return cat


def _task(n, text, category, created, list_id="taskList/42_2"):
    """A past item, already ticked off."""
    return {
        "metaId": "task/%s_%s" % (FAMILY, n),
        "text": text,
        "taskListId": list_id,
        "taskCategoryId": "taskCategory/%s_%s" % (FAMILY, category) if category else "",
        "creationDate": created,
        "complete": "true",
    }


def _ok(result):
    return {"a00": {"r": {"r": result}}}


def _rejected(message):
    return {"a00": {"ex": {"ex": {"FiZClassId": "400", "message": message}}}}


class FakeFamilyWall:
    email = "me@example.com"
    password = "correct horse battery staple"

    def __init__(self):
        # A shopping list the family created (weekly shopping), placed first on
        # purpose; FamilyWall's built-in shopping list (systemId, internal name);
        # and a list of another type (chores).
        self.lists = [
            {"metaId": "taskList/42_1", "name": "Spesa settimanale", "taskListType": "SHOPPING_LIST"},
            {
                "metaId": "taskList/42_2",
                "name": "SYS-CAT-SHOPPINGLIST",
                "taskListType": "SHOPPING_LIST",
                "systemId": "-10",
            },
            {"metaId": "taskList/42_3", "name": "Lavori", "taskListType": "OTHER"},
        ]
        self.suggestions = {
            "it_IT": [
                {"value": "Mela", "categoryId": "400", "alternates": []},
                {"value": "Pane", "categoryId": "402", "alternates": []},
                {"value": "Mozzarella", "categoryId": "403", "alternates": ["Fior di latte"]},
                {"value": "Latte", "categoryId": "403", "alternates": []},
                {"value": "Pesca", "categoryId": "400", "alternates": []},
                {"value": "Pesce", "categoryId": "401", "alternates": []},
            ],
            "en_US": [{"value": "Milk", "categoryId": "304", "alternates": []}],
            "en_GB": [{"value": "Milk", "categoryId": "304", "alternates": []}],
        }
        self.categories = [
            _category(400, "Frutta & Verdura", "it"),
            _category(402, "Panetteria", "it"),
            _category(403, "Latte & Formaggi", "it"),
            _category(404, "Piatti pronti & Surgelati", "it"),
            _category(410, "Casa", "it"),
            _category(300, "Fruits & Vegetables", "en"),
            _category(304, "Dairy & Eggs", "en"),
            _category(316, "Household", "en"),
            _category(9001, "Farmaci"),  # a category the family created (pharmacy)
            # a to-do list category (urgent): never used for shopping items
            {"metaId": "taskCategory/42_9002", "name": "Urgenti", "taskListType": "TODOS"},
        ]
        self.tasks = [  # the family's past items
            _task(1, "Candeline", 410, "2024-09-26T16:11:19.000Z"),
            _task(2, "Grissini", 402, "2024-10-03T10:00:00.000Z"),
            _task(3, "Grissini", 404, "2025-07-20T10:00:00.000Z"),  # moved since: newest wins
            _task(4, "Mela", 404, "2025-01-01T10:00:00.000Z"),  # not the catalogue's aisle
            _task(5, "Sale", 404, "2024-05-01T10:00:00.000Z"),
            _task(6, "Sale", None, "2026-11-09T10:00:00.000Z"),  # uncategorized: no hint
            _task(7, "Impasto pizza", 7777, "2025-03-01T10:00:00.000Z"),  # category deleted
            _task(8, "Cheddar", 304, "2026-12-01T10:00:00.000Z"),  # English category: unseen in Italian
            _task(9, "Chiamare idraulico", 9002, "2025-02-02T10:00:00.000Z", "taskList/42_3"),
        ]
        self.version = 0  # bumped on every change: the sync token
        self.deleted = []  # (version, metaId) of deleted tasks and categories
        self.refuse_sync_tokens = False
        for item in self.tasks + self.categories:
            self._touch(item)
        self.task_categories = {}  # task text -> taskCategoryId it was created with
        self.created_lists = []  # form of every taskcreatelist
        self.created_categories = []  # form of every taskcategoryput
        self.web_config = 'var FizConfig = {\n  BASIC_AUTHORIZATION:"%s"\n};' % CLIENT_ID
        self.tokens = set()  # the valid access tokens
        self.created = []  # (taskListId, text) of every created task
        self.calls = []  # (endpoint, form, headers)
        self.connections = []  # the client address of every API call: one per connection
        self.drop_on = set()  # endpoints that do their work, then close without answering
        self.cut_on = set()  # endpoints whose compressed answer arrives incomplete
        self.logins = 0
        self.expire_next = 0  # answer the next N authed calls with HTTP 401
        self.expire_on = set()  # endpoints whose next call finds the session expired
        self.odd_answers = {}  # endpoint -> result to answer with, whatever was asked
        self.html_next = 0  # answer the next N authed calls with HTML
        self.http_errors = {}  # endpoint -> HTTP status to return
        self.reject_texts = set()  # taskcreate2 texts to refuse
        self._ids = itertools.count(1)
        self._server: ThreadingHTTPServer | None = None

    # -- lifecycle ---------------------------------------------------------

    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"  # keeps connections open, like the real service
            disable_nagle_algorithm = True

            def do_GET(self):
                fake._handle(self)

            def do_POST(self):
                fake._handle(self)

            def log_message(self, *args):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        ).start()
        return self

    @property
    def server(self) -> ThreadingHTTPServer:
        assert self._server is not None, "start() the fake first"
        return self._server

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    @property
    def url(self):
        return "http://127.0.0.1:%d" % self.server.server_port

    # -- helpers for tests -------------------------------------------------

    def calls_to(self, endpoint):
        return [c for c in self.calls if c[0] == endpoint]

    def add_open_task(self, n, text, category=None, list_id="taskList/42_2"):
        """An item still to buy that someone else in the family added."""
        task = _task(n, text, category, "2026-12-01T10:00:00.000Z", list_id)
        self.tasks.append(self._touch({**task, "complete": "false"}))

    def tick_off(self, text):
        for task in self.tasks:
            if task["text"] == text:
                self._touch(task)["complete"] = "true"

    def delete_category(self, meta_id):
        self.categories = [c for c in self.categories if c["metaId"] != meta_id]
        self.version += 1
        self.deleted.append((self.version, meta_id))

    def _touch(self, item):
        self.version += 1
        item["_version"] = self.version
        return item

    def _sync(self, req, items, form):
        token = form.get("syncToken")
        if token and self.refuse_sync_tokens:
            self._json(req, _rejected("invalid sync token"))
            return
        since = int(token) if token else 0
        self._json(
            req,
            _ok(
                {
                    "updatedCreated": [i for i in items if i["_version"] > since],
                    "deletedIds": [m for v, m in self.deleted if v > since] if token else [],
                    "syncToken": str(self.version),
                    "isSync": "true" if token else "false",
                }
            ),
        )

    # -- request handling --------------------------------------------------

    def _handle(self, req):
        endpoint = req.path.rsplit("/", 1)[-1]
        length = int(req.headers.get("Content-Length") or 0)
        form = {
            k: v[0]
            for k, v in urllib.parse.parse_qs(
                req.rfile.read(length).decode("utf-8"), keep_blank_values=True
            ).items()
        }
        # Header names are case-insensitive: store them lowercased.
        self.calls.append((endpoint, form, {k.lower(): v for k, v in req.headers.items()}))

        if req.command == "POST":
            self.connections.append(req.client_address)

        if endpoint in self.http_errors:
            self._send(
                req,
                self.http_errors[endpoint],
                "error code: %d" % self.http_errors[endpoint],
                content_type="text/plain",
            )
            return
        if endpoint == "fiz_config.js":
            self._send(req, 200, self.web_config, content_type="application/javascript")
            return
        if endpoint == LOGIN:
            self._login(req, form)
            return

        token = (req.headers.get("Authorization") or "").removeprefix("Bearer ")
        if self.html_next:
            self.html_next -= 1
            self._send(req, 200, "<html><body>Please sign in</body></html>", content_type="text/html")
            return
        if self.expire_next or endpoint in self.expire_on:
            self.expire_next = max(0, self.expire_next - 1)
            self.expire_on.discard(endpoint)
            self.tokens.discard(token)
            self._send(req, 401, "")
            return
        if token not in self.tokens:
            self._send(req, 401, "")
            return

        if endpoint in self.odd_answers:
            self._json(req, _ok(self.odd_answers[endpoint]))
        elif endpoint == "taskgettasklists":
            self._json(req, _ok(self.lists))
        elif endpoint == "taskgettasksuggestionswcat":
            self._json(
                req,
                _ok(
                    {
                        "locale": form.get("locale"),
                        "listType": form.get("tasklistType"),
                        "suggestions": self.suggestions.get(form.get("locale", ""), []),
                    }
                ),
            )
        elif endpoint == "taskcategorysync":
            self._sync(req, self.categories, form)
        elif endpoint == "tasksync":
            self._sync(req, self.tasks, form)
        elif endpoint == "taskcreatelist":
            self.created_lists.append(form)
            new_list = {
                "metaId": "taskList/%s_%d" % (FAMILY, next(self._ids) + 100000),
                "name": form["name"],
                "taskListType": form["taskListType"],
            }
            self.lists.append(new_list)
            self._json(req, _ok(new_list))
        elif endpoint == "taskcategoryput":
            if not form.get("name"):
                self._json(req, _rejected("cat without a name"))
                return
            self.created_categories.append(form)
            cat = self._touch(_category(next(self._ids) + 100000, form["name"]))
            self.categories.append(cat)
            self._json(req, _ok(cat))
        elif endpoint == "taskcreate2":
            if form.get("text") in self.reject_texts:
                self._json(req, _rejected("cannot create task"))
                return
            self.created.append((form.get("taskListId"), form.get("text")))
            self.task_categories[form.get("text")] = form.get("taskCategoryId")
            task = self._touch(
                {
                    "metaId": "task/%s_%d" % (FAMILY, next(self._ids) + 100000),
                    "text": form.get("text"),
                    "taskListId": form.get("taskListId"),
                    "taskCategoryId": form.get("taskCategoryId"),
                    "creationDate": "2026-12-31T00:00:%02d.000Z" % (self.version % 60),
                    "complete": "false",
                }
            )
            self.tasks.append(task)
            self._json(req, _ok(task))
        elif endpoint == "taskmove":
            task = next((t for t in self.tasks if t["metaId"] == form.get("taskId")), None)
            if task is None:
                self._json(req, _rejected("unknown task"))
                return
            self._touch(task)["taskCategoryId"] = form.get("taskCategoryId")
            self._json(req, _ok({}))
        elif endpoint == "taskupdate2":  # changes only the fields it is given
            task = next((t for t in self.tasks if t["metaId"] == form.get("taskId")), None)
            if task is None:
                self._json(req, _rejected("unknown task"))
                return
            self._touch(task).update({k: v for k, v in form.items() if k in task})
            self._json(req, _ok(task))
        elif endpoint == "metadelete":
            meta_id = form.get("id.0")
            if meta_id not in [t["metaId"] for t in self.tasks]:
                self._json(req, _rejected("unknown object"))
                return
            self.tasks = [t for t in self.tasks if t["metaId"] != meta_id]
            self.version += 1
            self.deleted.append((self.version, meta_id))
            self._json(req, _ok("true"))
        else:
            self._json(req, _rejected("unknown call %s" % endpoint))

    def _login(self, req, form):
        self.logins += 1
        if req.headers.get("Authorization") != CLIENT_ID:
            self._send(req, 401, "")
            return
        if form.get("identifier") != self.email or form.get("password") != self.password:
            self._json(req, _rejected("Invalid credentials"))
            return
        token = "token-%d" % next(self._ids)
        self.tokens.add(token)
        answer = {"access_token": token, "token_type": "Bearer"}
        self._json(req, _ok(self.odd_answers.get(LOGIN, answer)))

    def _json(self, req, payload):
        self._send(req, 200, json.dumps(payload))

    def _send(self, req, status, body, content_type="application/json"):
        endpoint = req.path.rsplit("/", 1)[-1]
        if endpoint in self.drop_on:
            req.close_connection = True
            return
        data = body.encode("utf-8")
        req.send_response(status)
        if "gzip" in req.headers.get("Accept-Encoding", ""):
            data = gzip.compress(data)
            if endpoint in self.cut_on:
                data = data[: len(data) // 2]
            req.send_header("Content-Encoding", "gzip")
        req.send_header("Content-Type", content_type)
        req.send_header("Content-Length", str(len(data)))
        req.end_headers()
        req.wfile.write(data)
