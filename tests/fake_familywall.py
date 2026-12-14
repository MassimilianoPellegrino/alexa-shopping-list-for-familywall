"""A small in-process fake of the FamilyWall web API, for tests.

It speaks the same protocol the skill uses (form-encoded POST to /api/<call>,
JSON answers wrapped in "a00") and reproduces the behaviour that matters:

- log2in sets a JSESSIONID session cookie, an AWSALB load balancer cookie and
  returns a CSRF token;
- authenticated calls need the session cookie, the CSRF token header and the
  AWSALB cookie of the node that holds the session. A request without AWSALB
  is treated as landing on another node, which doesn't know the session and
  answers "not allowed by ruleset NOAUTHENT", like the real service did.
"""

import itertools
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NODE = "node-a"


def _ok(result):
    return {"a00": {"r": {"r": result}}}


def _unauthenticated(endpoint):
    return {"a00": {"un": {"un": {
        "FiZClassId": "501",
        "message": "Api %s is not allowed by ruleset NOAUTHENT" % endpoint,
    }}}}


def _rejected(message):
    return {"a00": {"ex": {"ex": {"FiZClassId": "400", "message": message}}}}


class FakeFamilyWall:
    email = "me@example.com"
    password = "correct horse battery staple"

    def __init__(self):
        self.lists = [
            {"metaId": "list-1", "name": "Spesa", "taskListType": "SHOPPING_LIST"},
            {"metaId": "list-2", "name": "Lavori", "taskListType": "TODO"},
        ]
        self.sessions = {}            # JSESSIONID -> {"token": ..., "node": ...}
        self.created = []             # (taskListId, text) of every created task
        self.calls = []               # (endpoint, form, cookies, headers)
        self.logins = 0
        self.expire_next = 0          # answer the next N authed calls with 501
        self.html_next = 0            # answer the next N authed calls with HTML
        self.http_errors = {}         # endpoint -> HTTP status to return
        self.reject_texts = set()     # taskcreate2 texts to refuse
        self._ids = itertools.count(1)
        self._server = None

    # -- lifecycle ---------------------------------------------------------

    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                fake._handle(self)

            def log_message(self, *args):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True).start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    @property
    def url(self):
        host, port = self._server.server_address
        return "http://%s:%d" % (host, port)

    # -- helpers for tests -------------------------------------------------

    def calls_to(self, endpoint):
        return [c for c in self.calls if c[0] == endpoint]

    # -- request handling --------------------------------------------------

    def _handle(self, req):
        endpoint = req.path.rsplit("/", 1)[-1]
        length = int(req.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in
                urllib.parse.parse_qs(req.rfile.read(length).decode("utf-8")).items()}
        cookies = {}
        for part in (req.headers.get("Cookie") or "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies[k] = v
        # Header names are case-insensitive (urllib sends "Tokencsrf"): store them lowercased.
        self.calls.append((endpoint, form, cookies, {k.lower(): v for k, v in req.headers.items()}))

        if endpoint in self.http_errors:
            self._send(req, self.http_errors[endpoint], "error code: %d" % self.http_errors[endpoint],
                       content_type="text/plain")
            return
        if endpoint == "log2in":
            self._login(req, form)
            return

        session = self.sessions.get(cookies.get("JSESSIONID"))
        if self.html_next:
            self.html_next -= 1
            self._send(req, 200, "<html><body>Please sign in</body></html>", content_type="text/html")
            return
        if self.expire_next:
            self.expire_next -= 1
            self.sessions.pop(cookies.get("JSESSIONID"), None)
            self._json(req, _unauthenticated(endpoint))
            return
        if (session is None
                or req.headers.get("tokencsrf") != session["token"]
                or cookies.get("AWSALB") != session["node"]):
            self._json(req, _unauthenticated(endpoint))
            return

        if endpoint == "taskgettasklists":
            self._json(req, _ok(self.lists))
        elif endpoint == "taskcreate2":
            if form.get("text") in self.reject_texts:
                self._json(req, _rejected("cannot create task"))
                return
            self.created.append((form.get("taskListId"), form.get("text")))
            self._json(req, _ok({"metaId": "task-%d" % next(self._ids)}))
        else:
            self._json(req, _rejected("unknown call %s" % endpoint))

    def _login(self, req, form):
        self.logins += 1
        if form.get("a00identifier") != self.email or form.get("a00password") != self.password:
            self._json(req, _rejected("Invalid credentials"))
            return
        jsid = "jsid-%d" % next(self._ids)
        token = "csrf-%d" % next(self._ids)
        self.sessions[jsid] = {"token": token, "node": NODE}
        self._json(req, _ok({"tokenCsrf": token}), cookies=[
            "JSESSIONID=%s; Path=/; HttpOnly" % jsid,
            "AWSALB=%s; Path=/" % NODE,
        ])

    def _json(self, req, payload, cookies=()):
        self._send(req, 200, json.dumps(payload), cookies=cookies)

    @staticmethod
    def _send(req, status, body, content_type="application/json", cookies=()):
        data = body.encode("utf-8")
        req.send_response(status)
        req.send_header("Content-Type", content_type)
        req.send_header("Content-Length", str(len(data)))
        for c in cookies:
            req.send_header("Set-Cookie", c)
        req.end_headers()
        req.wfile.write(data)
