"""Command line: python3 -m parity <contract|rust-canaries|t2|dist|corpus> ...

The Go agent is retired (D60). The commands that built, ran or compared Go
(run, verify, capture, canaries, oracle, catalog-source, the M5 and M12
drivers, `t2 run`, `dist release-go` and `dist run`) were removed in m43;
their evidence under evidence/ is the historical record (D27).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import agent


def _impl(spec: str, providers: Path | None = None) -> agent.Impl:
    label, _, path = spec.partition("=")
    if not path:
        raise SystemExit(f"expected LABEL=PATH, got {spec!r}")
    return agent.Impl(label=label, binary=Path(path).resolve(),
                      providers=providers.resolve() if providers else None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parity")
    sub = parser.add_subparsers(dest="command", required=True)

    con = sub.add_parser("contract", help="run a single-implementation contract suite")
    con.add_argument("--impl", required=True, help="LABEL=PATH")
    con.add_argument("--suite", required=True)
    con.add_argument("--out", type=Path)
    con.add_argument("--workers", type=int, default=6)
    con.add_argument("scenarios", nargs="*")

    rc = sub.add_parser("rust-canaries", help="patched Rust builds must turn their contract scenario red")
    rc.add_argument("--rust", required=True, type=Path, help="unpatched Rust candidate binary")
    rc.add_argument("--out", required=True, type=Path)
    rc.add_argument("--workers", type=int, default=6)

    t2 = sub.add_parser("t2", help="the golden VM images the dev VM and twins are built from")
    t2sub = t2.add_subparsers(dest="t2_command", required=True)
    t2sub.add_parser("golden", help="build the golden twin image once")
    t2sub.add_parser("golden-incus", help="build the nested-Incus golden (an overlay of the golden) once")
    t2sub.add_parser("golden-k3s", help="build the k3s golden (an overlay of the nested-Incus golden) once")
    t2sub.add_parser("golden-oci", help="build the OCI golden (an overlay of the k3s golden) once")
    t2sub.add_parser("golden-postgres", help="build the PostgreSQL golden (an overlay of the k3s golden) once")

    ds = sub.add_parser("dist", help="the clean-machine golden for distribution checks")
    dssub = ds.add_subparsers(dest="dist_command", required=True)
    dssub.add_parser("golden-debian", help="build the clean Debian golden once")

    sub.add_parser("corpus", help="regenerate scenarios/wire.json from parity/corpus.py")

    args = parser.parse_args(argv)
    if args.command == "contract":
        from . import contract
        summary = contract.run_suite(_impl(args.impl), args.suite, args.out, args.scenarios or None, args.workers)
        failed = [k for k, v in summary["items"].items() if v["status"] != "pass"]
        for key, item in sorted(summary["items"].items()):
            print(f"{item['status']:4}  {key}")
            for failure in item["failures"]:
                print(f"        {failure}")
        print(f"{len(summary['items']) - len(failed)}/{len(summary['items'])} contract scenarios pass")
        return 1 if failed else 0
    if args.command == "rust-canaries":
        from . import contract
        doc = contract.run_rust_canaries(args.rust.resolve(), args.out, args.workers)
        clean = not any(doc["baselineFailures"].values())
        return 0 if clean and all(r.get("caught") for r in doc["results"]) else 1
    if args.command == "t2":
        from . import t2
        build = {"golden": t2.build_golden, "golden-incus": t2.build_incus_golden, "golden-k3s": t2.build_k3s_golden,
                 "golden-oci": t2.build_oci_golden, "golden-postgres": t2.build_postgres_golden}[args.t2_command]
        print(json.dumps(build(), indent=1))
        return 0
    if args.command == "dist":
        from . import dist
        print(json.dumps(dist.build_debian_golden(), indent=1))
        return 0
    if args.command == "corpus":
        from . import corpus
        print(f"wire corpus v{corpus.VERSION}: {corpus.write()} steps -> {corpus.OUT_FILE.name}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
