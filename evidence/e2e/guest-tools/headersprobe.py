#!/usr/bin/env python3
"""m44: the response headers of a published service domain (D61), as JSON.

  headersprobe.py --url https://e2e-c8-<run>.opute.io/ --wait present
  headersprobe.py --instance e2e-s7 --host e2e-c8-<run>.opute.io --wait absent

With --url the page is fetched as a visitor fetches it, over verified TLS.
With --instance it is fetched from Traefik on that Incus instance's address,
port 80, with the hostname as the Host header, so the origin's own headers
(Server among them) are seen before any edge rewrites them. --wait polls until
Strict-Transport-Security is present or absent, up to --timeout seconds.

Prints {"status", "headers": {lower-case name: value}, "waited"}. No secret is
read or printed: the page is public.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request

NAMES = ("strict-transport-security", "x-content-type-options", "referrer-policy", "content-security-policy",
         "server")


def address(instance: str) -> str:
    """The instance's eth0 address: a K3s node also lists its flannel and CNI bridges."""
    out = subprocess.run(["incus", "list", instance, "-c", "4", "-f", "csv"], capture_output=True, text=True,
                         check=True).stdout
    return next(line.split()[0] for line in out.replace('"', "").splitlines() if "(eth0)" in line)


def fetch(url: str, host: str | None) -> tuple[int, dict]:
    headers = {"User-Agent": "opute-e2e-headersprobe"}
    if host:
        headers["Host"] = host
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url")
    p.add_argument("--instance")
    p.add_argument("--host")
    p.add_argument("--wait", choices=["present", "absent"], required=True)
    p.add_argument("--timeout", type=float, default=180)
    args = p.parse_args()
    url, host = args.url, None
    if args.instance:
        url, host = f"http://{address(args.instance)}/", args.host
    started, status, headers, last_error = time.time(), 0, {}, ""
    while True:
        try:
            status, headers = fetch(url, host)
            last_error = ""
            has = "strict-transport-security" in headers
            if status == 200 and has == (args.wait == "present"):
                break
        except (OSError, urllib.error.URLError) as e:
            last_error = type(e).__name__
        if time.time() - started > args.timeout:
            break
        time.sleep(3)
    print(json.dumps({"status": status, "headers": {k: headers[k] for k in NAMES if k in headers},
                      "waited": round(time.time() - started), "error": last_error}, sort_keys=True))


if __name__ == "__main__":
    main()
