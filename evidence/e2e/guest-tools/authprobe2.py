#!/usr/bin/env python3
"""m40 (gate e2e-auth-2): the operator's OAuth decisions in the agent's journal (D58).

Extends authprobe.py, which m37's gate pins and which stays as it recorded it:

  authprobe2.py op --binary BIN --state DIR [--clients LIST] COMMAND [ARGS...]
      one `opute-host-agent oauth COMMAND`, as the state's owner; prints its
      exit, output and stderr line
  authprobe2.py outbox --state DIR
      whether authz.sqlite has the operator_audit table, and its rows' events
  authprobe2.py audit --unit UNIT
      authprobe's journal scan, plus the operator lines (source=operator) by
      event and the operator decisions logged without that mark

Like authprobe.py it prints no secret, token, code or verifier.
"""
from __future__ import annotations

import argparse
import json
import sys

import authprobe


def op(a):
    rc, text, err = authprobe.operator(a, a.command, *a.args)
    return {"exit": rc, "text": text, "stderr": err}


def outbox(a):
    with authprobe.db(a.state) as conn:
        table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='operator_audit'").fetchone()
        events = [r[0] for r in conn.execute("SELECT event FROM operator_audit ORDER BY id")] if table else []
    return {"table": table is not None, "rows": len(events), "events": events}


OPERATOR = ("approve", "deny", "revoke-consent", "revoke-client", "rotate-secret")


def audit(a):
    out = authprobe.audit(a)
    lines = out["lines"]
    marked = [f for f in lines if f.get("source") == "operator"]
    counts = {}
    for f in marked:
        counts[f["event"]] = counts.get(f["event"], 0) + 1
    # An operator decision is an approval or denial the CLI made, or a
    # revocation only an operator runs; the agent's own lines lack the mark
    # (rotate-secret is left out: the agent logs it too, for a lost secret).
    unmarked = [f for f in lines if f.get("source") != "operator" and (
        f.get("decided_by") == "cli" or f.get("event") in ("revoke-consent", "revoke-client"))]
    # recorded_at differs per run: checked here, then left out of the lines
    out.update({"operator": counts, "unmarkedDecisions": len(unmarked),
                "recordedAtNumeric": all(f.get("recorded_at", "").isdigit() for f in marked),
                "operatorLines": [{k: v for k, v in f.items() if k != "recorded_at"} for f in marked]})
    return out


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command_name", required=True)
    o = sub.add_parser("op")
    o.add_argument("--binary", required=True)
    o.add_argument("--state", required=True)
    o.add_argument("--clients")
    o.add_argument("command")
    o.add_argument("args", nargs="*")
    b = sub.add_parser("outbox")
    b.add_argument("--state", required=True)
    au = sub.add_parser("audit")
    au.add_argument("--unit", required=True)
    a = p.parse_args()
    json.dump({"op": op, "outbox": outbox, "audit": audit}[a.command_name](a), sys.stdout)


if __name__ == "__main__":
    main()
