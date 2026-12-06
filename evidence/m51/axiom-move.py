#!/usr/bin/env python3
"""m51: move axiom.opute.io from its own guest axiom-k1 into namespace axiom of minimal-k1, with no downtime, by
Host Agent commands only (the owner's rule, 2026-12-06).

  python3 evidence/m51/axiom-move.py

Needs the site VM on 0.7.4 or later (D67): the old tunnel's removal must keep the CNAME the new tunnel took.

1. The static site recipe serves the page from minimal-k1 and points axiom.opute.io at its own new tunnel (on a site
   VM rebuilt on 0.7.4, site-restore.py has already done this and the run finds it in place).
2. The old tunnel axiom-opute-io is removed with its connector, if axiom-k1 still runs it; the CNAME, now the new
   tunnel's, stays (D67).
3. The guest axiom-k1 is deleted, if it exists.
4. Every site answers.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m35"))
import sitelib  # noqa: E402

OLD_GUEST = "axiom-k1"
OLD_TUNNEL = {"bindingId": "site", "hostname": "axiom.opute.io", "tunnelName": "axiom-opute-io",
              "localTarget": "http://traefik.kube-system.svc.cluster.local:80", "placement": "kubernetes",
              "targetUri": f"cluster:local:{OLD_GUEST}"}
TUNNELING = "opute.capability.tunneling."


def version_at_least(version, wanted):
    return tuple(int(x) for x in version.split("-")[0].split(".")) >= wanted


def main():
    agent = json.loads((sitelib.e2elib.DEV / "build.json").read_text())["agent"]["version"]
    if not version_at_least(agent, (0, 7, 4)):
        raise SystemExit(f"refused: the site VM runs {agent}; the move needs 0.7.4 (D67)")
    mail = sitelib.mail_records()
    sitelib.axiom_site()
    print("axiom.opute.io serves from minimal-k1 through", sitelib.AXIOM_TUNNEL, flush=True)
    removed = sitelib.task(TUNNELING + "remove-host-tunnel", OLD_TUNNEL, timeout=600)
    print("old tunnel removed:", json.dumps(removed)[:300], flush=True)
    probe = sitelib.call(TUNNELING + "probe-host-tunnel", {**OLD_TUNNEL, "tunnelName": sitelib.AXIOM_TUNNEL,
                                                             "targetUri": f"cluster:local:{sitelib.CLUSTER}"})
    if probe.get("routed") is not True:
        raise SystemExit(f"axiom.opute.io is not routed through {sitelib.AXIOM_TUNNEL}: {probe}")
    for _ in range(18):
        status, _ = sitelib.page("https://axiom.opute.io/")
        if status == 200:
            break
        time.sleep(10)
    # A site VM rebuilt on 0.7.4 never had the guest; only the old tunnel was left in Cloudflare.
    found = sitelib.raw("tools/call", {"name": "get_vm_info", "arguments": {"uri": f"container:local:{OLD_GUEST}",
                                                                            "fast": True}})
    if (found.get("result") or {}).get("isError") or "error" in found:
        print(f"{OLD_GUEST} does not exist on this site VM", flush=True)
    else:
        sitelib.task("delete_vm", {"uri": f"container:local:{OLD_GUEST}"}, timeout=600)
        print(f"{OLD_GUEST} deleted", flush=True)
    sitelib.check_sites(mail)


if __name__ == "__main__":
    main()
