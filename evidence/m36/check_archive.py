#!/usr/bin/env python3
"""m36: check that openspec/specs/ holds every requirement of the archived changes.

  check_archive.py           check, exit 1 on any problem
  check_archive.py --write   also rewrite coverage.json

The changes m36 archived are replayed in the order archive-order.json records:
for each requirement the last delta that touched it decides. An ADDED or
MODIFIED requirement must be in its spec with the same text and scenarios; a
REMOVED one must be gone. The contract spec's requirements from before m36 must
still be there unless a delta removed them. No spec may name a requirement
twice.

Committed journeys still name the delta paths they proved
(openspec/changes/<change>/specs/<capability>/spec.md): their receipts pin the
journey text, so it is not rewritten. Each such reference must resolve to a
requirement in openspec/specs/<capability>, or in a change still active; the
few that cite an old name are mapped in archive-order.json. A MODIFIED delta of
a requirement older than m36 must be listed as reviewed there, because a delta
written before a later decision was archived can revert that decision.

coverage.json lists, for each spec, the journeys that prove each requirement
and the tests its changes' tasks name, or that archive-order.json's
namedTests names for it after its changes were archived (m37). Every named
test must exist. check fails when coverage.json is out of date.

Beside the journeys stand the contract scenarios `make rust-suites` runs
(tools/parity/contracts, m41): each drives the real binary and names the
requirement it proves; contractReferences maps a scenario to a further
requirement it also proves. checkedBy names, per requirement, a check that is
neither a journey nor a Rust test (the release build, a test in
wunderous/host-agents); a check naming a file of this repository must find it.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CHANGES = ROOT / "openspec/changes"
ARCHIVE = CHANGES / "archive"
SPECS = ROOT / "openspec/specs"
JOURNEYS = ROOT / "evidence/e2e/journeys"
GATES = ROOT / "evidence/e2e/gates.json"
CRATES = ROOT / "crates"
CONTRACTS = ROOT / "tools/parity/contracts"
ORDER = HERE / "archive-order.json"
COVERAGE = HERE / "coverage.json"
DELTA_PATH = re.compile(r"^openspec/changes/([a-z0-9-]+)/specs/([a-z0-9-]+)/spec\.md$")
SPEC_PATH = re.compile(r"^openspec/specs/([a-z0-9-]+)/spec\.md$")
QUALIFIER = re.compile(r" \([^()]*\)$")
TEST_NAME = re.compile(r"`((?:[a-z_][a-z0-9_]*::)+[a-z_][a-z0-9_]*)`")


def normal(body):
    return "\n".join(line.rstrip() for line in body.strip().splitlines())


def requirements(text):
    """[(name, body)] of each '### Requirement:' block, in order."""
    out = []
    for block in re.split(r"(?m)^(?=### Requirement: )", text):
        m = re.match(r"### Requirement: (.+)", block)
        if m:
            body = re.split(r"(?m)^## ", block)[0]
            out.append((m.group(1).strip(), normal(body)))
    return out


def delta(text):
    """{op: {name: body}}; RENAMED maps the old name to the new one."""
    out = {"ADDED": {}, "MODIFIED": {}, "REMOVED": {}, "RENAMED": {}}
    for section in re.split(r"(?m)^(?=## )", text):
        m = re.match(r"## (ADDED|MODIFIED|REMOVED|RENAMED) Requirements", section)
        if not m:
            continue
        if m.group(1) == "RENAMED":
            for old, new in re.findall(r"FROM: `?### Requirement: (.+?)`?\s*\n\s*-?\s*TO: `?### Requirement: (.+?)`?\s*$",
                                       section, re.M):
                out["RENAMED"][old.strip()] = new.strip()
        else:
            out[m.group(1)].update(requirements(section))
    return out


def change_dir(name):
    if (CHANGES / name).is_dir():
        return CHANGES / name
    found = sorted(ARCHIVE.glob(f"*-{name}"))
    return found[-1] if found else None


def spec_requirements():
    return {p.parent.name: requirements(p.read_text()) for p in sorted(SPECS.glob("*/spec.md"))}


def check_specs(order, specs):
    problems = []
    for spec, reqs in specs.items():
        names = [n for n, _ in reqs]
        for name in sorted({n for n in names if names.count(n) > 1}):
            problems.append(f"{spec}: names {name!r} twice")
    have = {s: dict(r) for s, r in specs.items()}
    last = {}  # (spec, requirement) -> (change, op, body)
    reviewed = order["reviewedModifications"]
    touched = {}  # spec -> every archived change whose delta touches it
    for name in order["order"]:
        directory = change_dir(name)
        if directory is None or directory.parent != ARCHIVE:
            problems.append(f"{name}: not archived")
            continue
        for path in sorted((directory / "specs").glob("*/spec.md")):
            ops = delta(path.read_text())
            spec = path.parent.name
            touched.setdefault(spec, set()).add(name)
            for req in ops["MODIFIED"]:
                if req in order["baseRequirements"].get(spec, []) and name not in reviewed.get(spec, {}).get(req, []):
                    problems.append(f"{spec}: {name} modifies {req!r} from before m36 and is not in reviewedModifications")
            # openspec archive applies RENAMED, then REMOVED, MODIFIED and ADDED.
            for old, new in ops["RENAMED"].items():
                previous = last.get((spec, old))
                body = previous[2] if previous else None
                if body is not None:
                    body = body.replace(f"### Requirement: {old}", f"### Requirement: {new}", 1)
                last[(spec, old)] = (name, "REMOVED", None)
                last[(spec, new)] = (name, "RENAMED", body)
            for req in ops["REMOVED"]:
                last[(spec, req)] = (name, "REMOVED", None)
            for op in ("MODIFIED", "ADDED"):
                for req, body in ops[op].items():
                    last[(spec, req)] = (name, op, body)
    for (spec, req), (name, op, body) in sorted(last.items()):
        found = have.get(spec, {}).get(req)
        if op == "REMOVED":
            if found is not None:
                problems.append(f"{spec}: {req!r} is still there; {name} removed it")
        elif found is None:
            problems.append(f"{spec}: {req!r} is missing; {name} {op.lower()} it")
        elif body is not None and found != body:
            problems.append(f"{spec}: {req!r} differs from {name}'s text")
    for spec, names in order["baseRequirements"].items():
        for req in names:
            if req not in have.get(spec, {}) and last.get((spec, req), ("", ""))[1] != "REMOVED":
                problems.append(f"{spec}: {req!r} from before m36 is missing")
    return problems, touched


def journey_references(order, specs, problems):
    """{(spec, requirement): [journey ids]}, resolving delta paths to their spec."""
    have = {s: {n for n, _ in r} for s, r in specs.items()}
    mapped = {k: v for k, v in order["journeyReferences"].items() if k != "note"}
    used = set()
    refs = {}
    for path in sorted(JOURNEYS.glob("*.json")):
        journey = json.loads(path.read_text())
        for req in journey.get("requirements", []):
            spec_path, name = req["spec"], req["requirement"]
            m, s = DELTA_PATH.match(spec_path), SPEC_PATH.match(spec_path)
            if m:
                change, spec = m.groups()
                directory = change_dir(change)
                if directory is not None and directory.parent == CHANGES:
                    if (directory / "specs" / spec / "spec.md").exists():
                        continue  # proves a change that is still active
                    problems.append(f"{journey['id']}: {spec_path} does not exist")
                    continue
            elif s:
                spec = s.group(1)
            else:
                continue  # a document, catalog or README, not a spec
            if name not in have.get(spec, set()):
                name = QUALIFIER.sub("", name)  # "Requirement (step)" names the step that proves it
            if name not in have.get(spec, set()) and journey["id"] in mapped.get(name, {}).get("journeys", []):
                used.add((name, journey["id"]))
                spec, name = mapped[name]["spec"], mapped[name]["requirement"]
            if name not in have.get(spec, set()):
                problems.append(f"{journey['id']}: {name!r} is not a requirement of openspec/specs/{spec}")
                continue
            refs.setdefault((spec, name), []).append(journey["id"])
    for name, entry in mapped.items():
        for journey_id in entry["journeys"]:
            if (name, journey_id) not in used:
                problems.append(f"journeyReferences: {journey_id} no longer needs the mapping for {name!r}")
    return refs


def contract_references(order, specs, problems):
    """{(spec, requirement): ["contract/<suite>/<scenario>"]} from the contract suites."""
    have = {s: {n for n, _ in r} for s, r in specs.items()}
    mapped = {k: v for k, v in order["journeyReferences"].items() if k != "note"}
    used = set()
    refs = {}
    known = set()
    for path in sorted(CONTRACTS.glob("*.json")):
        suite = json.loads(path.read_text())
        m = re.search(r"/specs/([a-z0-9-]+)/spec\.md$", suite.get("spec", ""))
        if not m:
            problems.append(f"{path.name}: names no spec")
            continue
        spec = m.group(1)
        for scenario in suite["scenarios"]:
            ref = f"contract/{suite['suite']}/{scenario['id']}"
            known.add(ref)
            name = scenario.get("requirement", "")
            renamed = mapped.get(name, {})
            if name not in have.get(spec, set()) and ref in renamed.get("contracts", []):
                used.add((name, ref))
                spec, name = renamed["spec"], renamed["requirement"]
            if name not in have.get(spec, set()):
                problems.append(f"{ref}: {name!r} is not a requirement of openspec/specs/{spec}")
                continue
            refs.setdefault((spec, name), []).append(ref)
    for spec, reqs in order.get("contractReferences", {}).items():
        if spec == "note":
            continue
        for name, scenarios in reqs.items():
            if name not in have.get(spec, set()):
                problems.append(f"contractReferences: {name!r} is not a requirement of openspec/specs/{spec}")
            for ref in scenarios:
                if ref not in known:
                    problems.append(f"contractReferences: {ref} is not a contract scenario")
                refs.setdefault((spec, name), []).append(ref)
    for name, entry in mapped.items():
        for ref in entry.get("contracts", []):
            if (name, ref) not in used:
                problems.append(f"journeyReferences: {ref} no longer needs the mapping for {name!r}")
    return refs


def checked_by(order, specs, problems):
    """{(spec, requirement): [check]} for evidence that is neither a journey nor a Rust test."""
    have = {s: {n for n, _ in r} for s, r in specs.items()}
    out = {}
    for spec, reqs in order.get("checkedBy", {}).items():
        if spec == "note":
            continue
        for name, checks in reqs.items():
            if name not in have.get(spec, set()):
                problems.append(f"checkedBy: {name!r} is not a requirement of openspec/specs/{spec}")
            for check in checks:
                path = re.match(r"repo:([^\s:]+)", check)
                if path and not (ROOT / path.group(1)).exists():
                    problems.append(f"checkedBy: {spec}: {path.group(1)} does not exist")
            out[(spec, name)] = list(checks)
    return out


def rust_test_names():
    names = set()
    for path in CRATES.rglob("*.rs"):
        names.update(re.findall(r"(?m)^\s*(?:pub\s+)?(?:async\s+)?fn ([a-z_][a-z0-9_]*)", path.read_text()))
    return names


def coverage(specs, touched, refs, wording_only, named, checks, problems):
    gates = json.loads(GATES.read_text())
    gate_of = {j: g for g, spec in gates.items() for j in spec.get("journeys", {})}
    known = rust_test_names()
    for spec, tests in named.items():
        if spec not in specs:
            problems.append(f"namedTests: {spec} is not a spec")
        for test in tests:
            if test.rsplit("::", 1)[-1] not in known:
                problems.append(f"namedTests: {spec} names {test}, which no crate defines")
    out = {}
    for spec, reqs in specs.items():
        changes = sorted(touched.get(spec, ()))
        tests = set(named.get(spec, ()))
        # A wording-only change names the tests its text was checked against,
        # for every spec it touches at once, so they prove no one spec.
        for name in (c for c in changes if c not in wording_only):
            tasks = change_dir(name) / "tasks.md"
            if tasks.exists():
                tests.update(t for t in TEST_NAME.findall(tasks.read_text()) if t.rsplit("::", 1)[-1] in known)
        out[spec] = {
            "changes": changes,
            "tests": sorted(tests),
            "requirements": {
                req: sorted(j if j.startswith("contract/") else f"{gate_of.get(j, '-')}/{j}"
                            for j in refs.get((spec, req), [])) for req, _ in reqs
            },
        }
        spec_checks = {req: checks[(spec, req)] for req, _ in reqs if (spec, req) in checks}
        if spec_checks:
            out[spec]["checkedBy"] = spec_checks
    return out


def main():
    order = json.loads(ORDER.read_text())
    specs = spec_requirements()
    problems, touched = check_specs(order, specs)
    refs = journey_references(order, specs, problems)
    for key, scenarios in contract_references(order, specs, problems).items():
        refs.setdefault(key, []).extend(scenarios)
    checks = checked_by(order, specs, problems)
    named = {k: v for k, v in order.get("namedTests", {}).items() if k != "note"}
    cov = coverage(specs, touched, refs, set(order.get("wordingOnly", [])), named, checks, problems)
    text = json.dumps(cov, indent=1, sort_keys=True) + "\n"
    if "--write" in sys.argv[1:]:
        COVERAGE.write_text(text)
    elif not COVERAGE.exists() or COVERAGE.read_text() != text:
        problems.append("coverage.json is out of date: run check_archive.py --write")
    total = sum(len(r) for r in specs.values())
    bare = sum(1 for s in cov.values() for j in s["requirements"].values() if not j)
    untested = sum(1 for s in cov.values() for r, j in s["requirements"].items()
                   if not j and not s["tests"] and r not in s.get("checkedBy", {}))
    print(json.dumps({"pass": not problems, "specs": len(specs), "requirements": total, "archived": len(order["order"]),
                      "withoutJourney": bare, "withoutJourneyOrNamedTest": untested, "problems": problems}, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
