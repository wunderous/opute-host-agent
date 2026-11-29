#!/usr/bin/env python3
"""OAuth issuance as a client and an operator see it (m37), run as root inside the dev VM.

Every value a step handles (client secrets, tokens, codes, PKCE verifiers) is
kept in WORK (0700 root) and joins the markers file, so `audit` can search the
agent's journal for each one. Values never leave this tool: it prints
statuses, error codes, counts, modes and names only.

  authprobe.py files --state S
      the credentials directory and files (mode, owner), the clients table
      (confidential, whether a hash is stored and matches the file's secret),
      and whether any secret's plaintext is in the store's files; marks the
      secrets
  authprobe.py mint --port P --state S --client ID (--cred FILE | --secret NAME | --no-secret | --wrong)
                    [--resource URI] [--host H] [--https] [--basic] [--save NAME]
      one client_credentials grant and the token rows it added; --host and
      --https send Host and X-Forwarded-Proto as a tunnel does; --save keeps
      the token under NAME
  authprobe.py use --port P --token NAME [--host H] [--https]
      one tools/list with a saved token
  authprobe.py backoff --port P --client ID --cred FILE
      five failing grants for ID, then one with the valid secret, then one
      more failing grant
  authprobe.py authz MODE --port P --binary B --state S [--token NAME]
      the bootstrap client's interactive authorization, the operator acting
      through `opute-host-agent oauth` as the state's owner. MODE is approve,
      deny, http (every HTTP attempt to decide a pending request), consent
      (remembered, then revoked), prefix (a lookalike redirect) or flood
  authprobe.py rotate --port P --binary B --state S --client ID --token NAME
      `oauth rotate-secret ID`, then the old secret, the old token and the
      new secret
  authprobe.py gone --port P --state S --client ID --token NAME
      after a restart without ID: its credential file, its row, its tokens
  authprobe.py keep NAME
      a value from stdin (a test bearer, a client secret) kept as NAME: a
      saved token under token:NAME, or a marker NAME given as --secret
  authprobe.py revoke --port P --token NAME
      RFC 7009 revocation of a saved token, then one tools/list with it
  authprobe.py schema --state S
      the store's tables, their columns and row counts, the recorded
      migrations, revoked and live token counts, and each credential file's
      digest
  authprobe.py writeonly --port P --token NAME
      for each PostgreSQL service tool listed, the relay token's schema
      (writeOnly, type, minLength) at relayToken and localRelay.relayToken
  authprobe.py audit --unit U
      the oauth lines in the unit's journal, by event, the fields of each
      line, and every marker's hits (raw and base64) in the whole journal
"""
import argparse
import base64
import hashlib
import json
import os
import pwd
import re
import sqlite3
import stat
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

WORK = os.environ.get("E2E_AUTH_WORK", "/root/e2e-auth")
MARKERS = f"{WORK}/markers.json"
BOOTSTRAP = "host-agent-bootstrap"
REDIRECT = "http://127.0.0.1/callback"


PROTOCOL = "2026-07-28"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def http(port, method="GET", path="/", query=None, form=None, headers=None, basic=None, json_body=None):
    """One request; redirects are returned, every response header is kept (lower-cased)."""
    url = f"http://127.0.0.1:{port}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    hdrs, data = dict(headers or {}), None
    if form is not None:
        data, hdrs["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif json_body is not None:
        data, hdrs["Content-Type"] = json.dumps(json_body).encode(), "application/json"
    if basic:
        hdrs["Authorization"] = "Basic " + base64.b64encode(f"{basic[0]}:{basic[1]}".encode()).decode()
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            raw, status, rh = response.read(), response.status, response.headers
    except urllib.error.HTTPError as error:
        raw, status, rh = error.read(), error.code, error.headers
    text = raw.decode(errors="replace")
    try:
        parsed = json.loads(text) if text.strip() else None
    except ValueError:
        parsed = None
    return {"status": status, "headers": {k.lower(): v for k, v in rh.items()}, "json": parsed, "raw": text}


def mcp(port, bearer, method, headers=None):
    """One modern JSON-RPC request with a bearer, as a client sends it."""
    hdrs = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": PROTOCOL,
            "Mcp-Method": method, "Origin": f"http://127.0.0.1:{port}", **(headers or {})}
    if bearer:
        hdrs["Authorization"] = f"Bearer {bearer}"
    params = {"_meta": {"io.modelcontextprotocol/protocolVersion": PROTOCOL,
                        "io.modelcontextprotocol/clientCapabilities": {},
                        "io.modelcontextprotocol/clientInfo": {"name": "opute-e2e-auth", "version": "1"}}}
    resp = http(port, "POST", "/mcp", json_body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers=hdrs)
    if resp["json"] is None and resp["raw"].startswith(("event:", "data:")):
        events = [json.loads(line[5:]) for line in resp["raw"].splitlines() if line.startswith("data:")]
        resp["json"] = events[-1] if events else None
    return resp


def tool_names(resp):
    return [t["name"] for t in (((resp.get("json") or {}).get("result") or {}).get("tools") or [])]


def work():
    os.makedirs(f"{WORK}/tokens", mode=0o700, exist_ok=True)
    os.chmod(WORK, 0o700)


def mark(name, value):
    work()
    markers = json.load(open(MARKERS)) if os.path.exists(MARKERS) else {}
    markers[name] = value
    fd = os.open(MARKERS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(markers, f)


def marker(name):
    return json.load(open(MARKERS))[name]


def save(name, token):
    mark(f"token:{name}", token)
    fd = os.open(f"{WORK}/tokens/{name}", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)


def token(name):
    return open(f"{WORK}/tokens/{name}").read()


def db(state):
    return sqlite3.connect(f"file:{state}/authz.sqlite?mode=ro", uri=True)


def count(state, sql, *args):
    with db(state) as conn:
        return conn.execute(sql, args).fetchone()[0]


def owner(path):
    st = os.stat(path)
    return {"mode": oct(stat.S_IMODE(st.st_mode)), "owner": pwd.getpwuid(st.st_uid).pw_name}


def secret_of(path):
    return json.loads(open(path, "rb").read())["client_secret"]


def headers(a):
    out = {}
    if a.host:
        # a client reaching the public host sends that origin
        out["Host"] = a.host
        out["Origin"] = f"{'https' if a.https else 'http'}://{a.host}"
    if a.https:
        out["X-Forwarded-Proto"] = "https"
    return out


def body(resp):
    return resp["json"] if isinstance(resp.get("json"), dict) else {}


def files(a):
    creds = f"{a.state}/credentials"
    out = {"dir": owner(creds), "files": {}}
    secrets = {}
    for name in sorted(os.listdir(creds)):
        path = f"{creds}/{name}"
        out["files"][name] = owner(path)
        client = name.removesuffix(".json")
        secrets[client] = secret_of(path)
        mark(f"secret:{client}", secrets[client])
    with db(a.state) as conn:
        rows = conn.execute("SELECT client_id, confidential, secret_hash FROM clients ORDER BY client_id").fetchall()
    out["clients"] = {c: {"confidential": bool(conf), "hash": bool(h),
                          "matches": c in secrets and h == hashlib.sha256(secrets[c].encode()).hexdigest()}
                      for c, conf, h in rows}
    store = b"".join(open(p, "rb").read() for p in (f"{a.state}/authz.sqlite", f"{a.state}/authz.sqlite-wal")
                     if os.path.exists(p))
    out["plaintextInStore"] = sorted(c for c, s in secrets.items() if s.encode() in store)
    return out


def grant(port, form, hdrs, basic=None):
    return http(port, "POST", "/oauth/token", form=form, headers=hdrs, basic=basic)


def mint(a):
    if a.cred:
        secret = secret_of(a.cred)
    elif a.secret:
        secret = marker(a.secret)
    elif a.wrong:
        secret = "e2e-wrong-" + hashlib.sha256(os.urandom(16)).hexdigest()
    else:
        secret = None
    scheme = "https" if a.https else "http"
    resource = a.resource or f"{scheme}://{a.host or f'127.0.0.1:{a.port}'}/mcp"
    form = {"grant_type": "client_credentials", "resource": resource}
    basic = None
    if a.basic and secret is not None:
        basic = [a.client, secret]
    else:
        form["client_id"] = a.client
        if secret is not None:
            form["client_secret"] = secret
    before = count(a.state, "SELECT COUNT(*) FROM tokens")
    resp = grant(a.port, form, headers(a), basic)
    b = body(resp)
    out = {"status": resp["status"], "error": b.get("error"), "issued": bool(b.get("access_token")),
           "resource": b.get("resource"), "rowsAdded": count(a.state, "SELECT COUNT(*) FROM tokens") - before,
           "wwwAuthenticate": resp["headers"].get("www-authenticate")}
    if b.get("access_token") and a.save:
        save(a.save, b["access_token"])
    return out


def use(a):
    listed = mcp(a.port, token(a.token), "tools/list", headers=headers(a))
    return {"status": listed["status"], "tools": len(tool_names(listed))}


def backoff(a):
    good = secret_of(a.cred)
    resource = f"http://127.0.0.1:{a.port}/mcp"
    fail = {"grant_type": "client_credentials", "client_id": a.client, "client_secret": "e2e-wrong", "resource": resource}
    statuses = [grant(a.port, fail, {}).get("status") for _ in range(5)]
    valid = grant(a.port, {**fail, "client_secret": good}, {})
    after = grant(a.port, fail, {})
    if body(valid).get("access_token"):
        mark("token:backoffValid", body(valid)["access_token"])
    return {"failing": statuses, "valid": valid.get("status"), "validIssued": bool(body(valid).get("access_token")),
            "after": after.get("status"), "afterError": body(after).get("error")}


# --- interactive authorization ---------------------------------------------------------

def operator(a, *args):
    """`opute-host-agent oauth ...` as the state's owner, with the agent's client list."""
    user = pwd.getpwuid(os.stat(a.state).st_uid).pw_name
    as_user = ["runuser", "-u", user, "--"] if os.geteuid() == 0 else []
    env = ["env", f"OPUTE_OAUTH_CLIENTS={a.clients}"] if getattr(a, "clients", None) else []
    argv = as_user + env + [a.binary, "oauth", *args, "--state-dir", a.state]
    p = subprocess.run(argv, capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def start(a, redirect=REDIRECT, label="flow"):
    verifier = "e2e-verifier-" + hashlib.sha256(os.urandom(32)).hexdigest()
    mark(f"verifier:{label}", verifier)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    form = {"response_type": "code", "client_id": BOOTSTRAP, "redirect_uri": redirect,
            "resource": f"http://127.0.0.1:{a.port}/mcp", "code_challenge": challenge,
            "code_challenge_method": "S256", "state": f"e2e-{label}"}
    page = http(a.port, "POST", "/oauth/authorize", form=form)
    raw = page["raw"]
    request = re.search(r"request=([0-9a-f]+)", raw)
    return {"page": page, "raw": raw, "request": request.group(1) if request else None, "verifier": verifier}


def user_code(a, request):
    with db(a.state) as conn:
        row = conn.execute("SELECT user_code FROM pending_authorizations WHERE id=?", (request,)).fetchone()
    return row[0] if row else None


def status_of(a, request):
    with db(a.state) as conn:
        row = conn.execute("SELECT status FROM pending_authorizations WHERE id=?", (request,)).fetchone()
    return row[0] if row else None


def poll(a, request):
    resp = http(a.port, "GET", "/oauth/authorize/status", query={"request": request})
    location = resp["headers"].get("location", "")
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
    if "code" in query:
        mark(f"code:{request}", query["code"])
    return resp.get("status"), location, query


def redeem(a, code, verifier, label):
    resp = grant(a.port, {"grant_type": "authorization_code", "code": code, "client_id": BOOTSTRAP,
                          "redirect_uri": REDIRECT, "code_verifier": verifier,
                          "resource": f"http://127.0.0.1:{a.port}/mcp"}, {})
    b = body(resp)
    if b.get("access_token"):
        save(label, b["access_token"])
    return {"status": resp["status"], "issued": bool(b.get("access_token")), "resource": b.get("resource"),
            "error": b.get("error")}


def page_facts(flow):
    page = flow["page"]
    hdrs = page["headers"]
    raw = flow["raw"]
    return {"pageStatus": page.get("status"), "control": any(t in raw for t in ("<form", "<button", "<input")),
            "names": "opute-host-agent oauth approve" in raw,
            "frameOptions": hdrs.get("x-frame-options"), "cacheControl": hdrs.get("cache-control"),
            "csp": hdrs.get("content-security-policy")}


def without(location):
    """A redirect with its code replaced, for the record."""
    return re.sub(r"code=[^&]+", "code=CODE", location)


def authz(a):
    mode = a.mode
    if mode == "approve":
        flow = start(a, label="approve")
        out = page_facts(flow)
        out["rowStatus"] = status_of(a, flow["request"])
        out["waiting"] = poll(a, flow["request"])[0]
        code = user_code(a, flow["request"])
        rc, text, err = operator(a, "approve", "--once", code)
        out["approve"] = {"exit": rc, "text": text.replace(code, "USERCODE"), "stderr": err}
        status, location, query = poll(a, flow["request"])
        out.update({"redirectStatus": status, "redirect": without(location),
                    "hasCode": "code" in query, "iss": query.get("iss"), "state": query.get("state")})
        again = poll(a, flow["request"])
        out["secondPoll"] = {"status": again[0], "hasCode": "code" in again[2]}
        out["redeem"] = redeem(a, query.get("code", ""), flow["verifier"], "approved") if "code" in query else None
        out["reuse"] = redeem(a, query.get("code", ""), flow["verifier"], "reused") if "code" in query else None
        return out
    if mode == "deny":
        flow = start(a, label="deny")
        code = user_code(a, flow["request"])
        codes = count(a.state, "SELECT COUNT(*) FROM codes")
        rc, text, err = operator(a, "deny", code)
        status, location, query = poll(a, flow["request"])
        late = operator(a, "approve", code)
        return {"deny": {"exit": rc, "text": text.replace(code, "USERCODE")}, "redirectStatus": status,
                "error": query.get("error"), "hasCode": "code" in query, "state": query.get("state"),
                "codesAdded": count(a.state, "SELECT COUNT(*) FROM codes") - codes,
                "rowStatus": status_of(a, flow["request"]),
                "lateApprove": {"exit": late[0], "stderr": late[2].replace(code, "USERCODE")}}
    if mode == "http":
        flow = start(a, label="http")
        req, code = flow["request"], user_code(a, flow["request"])
        bearer = {"Authorization": f"Bearer {token(a.token)}"} if a.token else {}
        decide = {"request": req, "user_code": code, "code": code, "decision": "approve", "approve": "1",
                  "action": "approve", "status": "approved"}
        attempts = []
        for hdrs in ({}, bearer):
            for method, path in (("POST", "/oauth/authorize/status"), ("GET", "/oauth/authorize/status"),
                                 ("POST", "/oauth/authorize"), ("PUT", "/oauth/authorize"),
                                 ("POST", "/oauth/approve"), ("POST", "/oauth/token")):
                kw = {"query": decide} if method == "GET" else {"form": {**decide, "grant_type": "approve"}}
                resp = http(a.port, method, path, headers=hdrs, **kw)
                attempts.append({"method": method, "path": path, "bearer": bool(hdrs), "status": resp["status"],
                                 "rowStatus": status_of(a, req)})
        names = tool_names(mcp(a.port, token(a.token), "tools/list")) if a.token else []
        status, _, query = poll(a, req)
        rc, _, _ = operator(a, "deny", code)
        return {"attempts": attempts, "stillPending": all(x["rowStatus"] == "pending" for x in attempts),
                "pollAfter": status, "pollHasCode": "code" in query, "oauthTools": sorted(n for n in names if "oauth" in n),
                "cleanupDeny": rc}
    if mode == "consent":
        resource = f"http://127.0.0.1:{a.port}/mcp"
        first = start(a, label="consent1")
        code = user_code(a, first["request"])
        rc, _, _ = operator(a, "approve", code)
        _, _, query = poll(a, first["request"])
        one = redeem(a, query.get("code", ""), first["verifier"], "consent1")
        pending = count(a.state, "SELECT COUNT(*) FROM pending_authorizations")
        second = start(a, label="consent2")
        location = second["page"]["headers"].get("location", "")
        q2 = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
        if "code" in q2:
            mark("code:consent2", q2["code"])
        two = redeem(a, q2.get("code", ""), second["verifier"], "consent2")
        added = count(a.state, "SELECT COUNT(*) FROM pending_authorizations") - pending
        listed = operator(a, "consents")[1]
        revoke = operator(a, "revoke-consent", BOOTSTRAP, resource)
        after = {n: mcp(a.port, token(n), "tools/list").get("status") for n in ("consent1", "consent2")}
        third = start(a, label="consent3")
        rc3, _, _ = operator(a, "deny", user_code(a, third["request"]) or "")
        return {"approveExit": rc, "first": one, "secondStatus": second["page"].get("status"),
                "secondHasCode": "code" in q2, "second": two, "pendingAdded": added,
                "consentListed": BOOTSTRAP in listed and resource in listed,
                "revoke": {"exit": revoke[0], "text": revoke[1]}, "tokensAfterRevoke": after,
                "thirdStatus": third["page"].get("status"), "thirdPending": third["request"] is not None,
                "cleanupDeny": rc3}
    if mode == "prefix":
        pending = count(a.state, "SELECT COUNT(*) FROM pending_authorizations")
        flow = start(a, redirect="http://127.0.0.1.attacker.example/callback", label="prefix")
        page = flow["page"]
        return {"status": page.get("status"), "body": flow["raw"].strip()[:200],
                "location": page["headers"].get("location"),
                "pendingAdded": count(a.state, "SELECT COUNT(*) FROM pending_authorizations") - pending}
    if mode == "flood":
        flows = [start(a, label=f"flood{i}") for i in range(3)]
        pending = count(a.state, "SELECT COUNT(*) FROM pending_authorizations WHERE status='pending'")
        rows = count(a.state, "SELECT COUNT(*) FROM pending_authorizations")
        fourth = start(a, label="flood3")
        location = fourth["page"]["headers"].get("location", "")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(location).query))
        denied = [operator(a, "deny", user_code(a, f["request"]) or "")[0] for f in flows]
        return {"opened": [f["page"].get("status") for f in flows], "pendingBefore": pending,
                "fourthStatus": fourth["page"].get("status"), "fourthError": query.get("error"),
                "rowsAdded": count(a.state, "SELECT COUNT(*) FROM pending_authorizations") - rows,
                "cleanupDeny": denied}
    raise SystemExit(f"unknown mode {mode}")


def rotate(a):
    path = f"{a.state}/credentials/{a.client}.json"
    old, before = secret_of(path), hashlib.sha256(open(path, "rb").read()).hexdigest()
    rc, text, err = operator(a, "rotate-secret", a.client)
    new = secret_of(path)
    mark(f"secret:{a.client}:rotated", new)
    resource = f"http://127.0.0.1:{a.port}/mcp"
    form = {"grant_type": "client_credentials", "client_id": a.client, "resource": resource}
    old_grant = grant(a.port, {**form, "client_secret": old}, {})
    new_grant = grant(a.port, {**form, "client_secret": new}, {})
    if body(new_grant).get("access_token"):
        save("rotated", body(new_grant)["access_token"])
    return {"exit": rc, "text": text, "stderr": err, "fileChanged": before != hashlib.sha256(open(path, "rb").read()).hexdigest(),
            "file": owner(path), "oldSecret": old_grant.get("status"), "oldSecretError": body(old_grant).get("error"),
            "oldToken": mcp(a.port, token(a.token), "tools/list").get("status"),
            "newSecret": new_grant.get("status"),
            "newToken": mcp(a.port, token("rotated"), "tools/list").get("status") if body(new_grant).get("access_token") else None}


def gone(a):
    with db(a.state) as conn:
        row = conn.execute("SELECT COUNT(*) FROM clients WHERE client_id=?", (a.client,)).fetchone()[0]
        live = conn.execute("SELECT COUNT(*) FROM tokens WHERE client_id=? AND revoked=0", (a.client,)).fetchone()[0]
    return {"credentialFile": os.path.exists(f"{a.state}/credentials/{a.client}.json"), "row": row,
            "liveTokens": live, "token": mcp(a.port, token(a.token), "tools/list").get("status")}


def keep(a):
    value = sys.stdin.read().strip()
    if a.name.startswith("token:"):
        save(a.name.removeprefix("token:"), value)
    else:
        mark(a.name, value)
    return {"kept": a.name, "length": len(value)}


def revoke(a):
    resp = http(a.port, "POST", "/oauth/revoke", form={"token": token(a.token)})
    return {"status": resp["status"], "after": mcp(a.port, token(a.token), "tools/list")["status"]}


def schema(a):
    with db(a.state) as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        out = {"tables": {t: {"columns": [c[1] for c in conn.execute(f"PRAGMA table_info('{t}')")],
                              "rows": conn.execute(f"SELECT COUNT(*) FROM '{t}'").fetchone()[0]} for t in tables}}
        if "schema_migrations" in tables:
            out["migrations"] = [r[0] for r in conn.execute("SELECT id FROM schema_migrations ORDER BY id")]
        out["revoked"] = conn.execute("SELECT COUNT(*) FROM tokens WHERE revoked=1").fetchone()[0]
        out["live"] = conn.execute("SELECT COUNT(*) FROM tokens WHERE revoked=0").fetchone()[0]
    creds = f"{a.state}/credentials"
    out["credentials"] = {n: hashlib.sha256(open(f"{creds}/{n}", "rb").read()).hexdigest()
                          for n in sorted(os.listdir(creds))} if os.path.isdir(creds) else {}
    return out


def writeonly(a):
    tools = {t["name"]: t for t in (((mcp(a.port, token(a.token), "tools/list").get("json") or {})
                                     .get("result") or {}).get("tools") or [])}
    out = {}
    for name, tool in sorted(tools.items()):
        if "postgresql_service" not in name:
            continue
        props = tool["inputSchema"].get("properties", {})
        for path, schema in (("relayToken", props.get("relayToken")),
                             ("localRelay.relayToken", (props.get("localRelay") or {}).get("properties", {})
                              .get("relayToken"))):
            if schema is not None:
                out[f"{name}/{path}"] = {k: schema.get(k) for k in ("writeOnly", "type", "minLength")}
    return out


LINE = re.compile(r'msg=oauth (.*)$')
FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S*)')


def audit(a):
    journal = subprocess.run(["journalctl", "-u", a.unit, "--no-pager", "-o", "cat"], capture_output=True,
                             text=True).stdout
    events = {}
    lines = []
    for line in journal.splitlines():
        m = LINE.search(line)
        if not m:
            continue
        fields = {k: v.strip('"') for k, v in FIELD.findall(m.group(1))}
        events[fields.get("event", "?")] = events.get(fields.get("event", "?"), 0) + 1
        lines.append(fields)
    hits = {}
    for name, value in json.load(open(MARKERS)).items():
        forms = [value] + [base64.b64encode(value.encode()[i:]).decode()[2:-2] for i in range(3)]
        n = sum(journal.count(f) for f in forms if len(f) >= 16)
        if n:
            hits[name] = n
    kinds = sorted({n.split(":")[0] for n in json.load(open(MARKERS))})
    return {"events": events, "lines": lines, "markerKinds": kinds, "markers": len(json.load(open(MARKERS))),
            "hits": hits}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("files")
    f.add_argument("--state", required=True)
    m = sub.add_parser("mint")
    for s in (m,):
        s.add_argument("--port", type=int, required=True)
        s.add_argument("--state", required=True)
        s.add_argument("--client", required=True)
        s.add_argument("--cred")
        s.add_argument("--secret")
        s.add_argument("--no-secret", action="store_true")
        s.add_argument("--wrong", action="store_true")
        s.add_argument("--resource")
        s.add_argument("--host")
        s.add_argument("--https", action="store_true")
        s.add_argument("--basic", action="store_true")
        s.add_argument("--save")
    u = sub.add_parser("use")
    u.add_argument("--port", type=int, required=True)
    u.add_argument("--token", required=True)
    u.add_argument("--host")
    u.add_argument("--https", action="store_true")
    b = sub.add_parser("backoff")
    b.add_argument("--port", type=int, required=True)
    b.add_argument("--client", required=True)
    b.add_argument("--cred", required=True)
    z = sub.add_parser("authz")
    z.add_argument("mode")
    z.add_argument("--port", type=int, required=True)
    z.add_argument("--binary", required=True)
    z.add_argument("--state", required=True)
    z.add_argument("--token")
    z.add_argument("--clients")
    r = sub.add_parser("rotate")
    r.add_argument("--port", type=int, required=True)
    r.add_argument("--binary", required=True)
    r.add_argument("--state", required=True)
    r.add_argument("--client", required=True)
    r.add_argument("--token", required=True)
    r.add_argument("--clients")
    g = sub.add_parser("gone")
    g.add_argument("--port", type=int, required=True)
    g.add_argument("--state", required=True)
    g.add_argument("--client", required=True)
    g.add_argument("--token", required=True)
    k = sub.add_parser("keep")
    k.add_argument("name")
    rv = sub.add_parser("revoke")
    rv.add_argument("--port", type=int, required=True)
    rv.add_argument("--token", required=True)
    sc = sub.add_parser("schema")
    sc.add_argument("--state", required=True)
    wo = sub.add_parser("writeonly")
    wo.add_argument("--port", type=int, required=True)
    wo.add_argument("--token", required=True)
    au = sub.add_parser("audit")
    au.add_argument("--unit", required=True)
    a = p.parse_args()
    commands = {"files": files, "mint": mint, "use": use, "backoff": backoff, "authz": authz, "rotate": rotate,
                "gone": gone, "keep": keep, "revoke": revoke, "schema": schema, "writeonly": writeonly, "audit": audit}
    json.dump(commands[a.command](a), sys.stdout)


if __name__ == "__main__":
    main()
