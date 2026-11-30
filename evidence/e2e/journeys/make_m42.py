#!/usr/bin/env python3
"""Write the m42 cutover journey (gate e2e-cutover-058) as JSON.

  python3 evidence/e2e/journeys/make_m42.py

D60 retires Go: a host still on Go v0.2.4 upgrades straight to the current
release. e2e4.cutover proved that path on 0.5.0 (m28-r1); since then no run
started a Rust release on Go's state. m42.cutover is e2e4.cutover on a VM
built from the published 0.5.8 release set (rust-0.5.8-rc1, byte-identical:
`E2E_VERSION=0.5.8 devvm.py build`). e2e4.cutover's journey and gate stay as
m28 pinned them.
"""
from __future__ import annotations

import json

import make_e2e1 as base
import make_e2e4a as e4
from make_e2e1 import HERE

GATE = "e2e-cutover-058"
VERSION = "0.5.8"
REL = f"/opt/opute-e2e/releases/rust/v{VERSION}"


def cutover() -> dict:
    j = e4.cutover()
    # make_e2e1 names the 0.5.0 VM; this VM's release is 0.5.8, in every step and the cleanup
    text = json.dumps({k: j[k] for k in ("steps", "requirements", "cleanup")}).replace(base.REL, REL).replace(
        json.dumps(base.RUST_MATCH)[1:-1], json.dumps("\n" + VERSION.replace(".", "\\.") + "\n$")[1:-1])
    j.update(json.loads(text), id="m42.cutover", gate=GATE,
             description=j["description"].replace("the Rust release", f"the published {VERSION} release"),
             inputs={**j["inputs"], "agent": f"the VM's agent, built from the published {VERSION} release set "
                                              "(rust-0.5.8-rc1, SHA256SUMS pinned in the VM build)"})
    return j


JOURNEYS = [cutover]


def render() -> dict[str, str]:
    return {f"{j['id']}.json": json.dumps(j, indent=1) + "\n" for j in (make() for make in JOURNEYS)}


if __name__ == "__main__":
    for name, text in render().items():
        (HERE / name).write_text(text)
        print(name)
