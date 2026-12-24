#!/usr/bin/env python3
"""Offline help for the virtuoso-skill-dev skill itself.

Query the skill's own CLI commands, test-harness functions, helper scripts and
documentation. No Virtuoso connection is required. For Cadence SKILL function
names/syntax use scripts/api_lookup.py instead.

Examples:
    python scripts/skill_help.py
    python scripts/skill_help.py --list
    python scripts/skill_help.py vsdevTest
    python scripts/skill_help.py --search timeout
    python scripts/skill_help.py check --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent

# Curated public surface. Keep signatures in sync with SKILL.md and the
# references; the long-form docs remain the source for deep detail.
FUNCTIONS: Dict[str, Dict[str, Any]] = {
    "check": {
        "kind": "CLI",
        "signature": "scripts/skilldev.py check FILE [FILE ...] [--json] [--strict-warnings] [-v]",
        "summary": "Offline lexer-level checks for .il files: delimiters, unterminated strings/comments, duplicate top-level procedure definitions and risky-call warnings.",
        "examples": [
            "python scripts/skilldev.py check source.il source_tests.il",
            "python scripts/skilldev.py check source.il --json --strict-warnings",
        ],
        "notes": "Not a compiler; a clean check is not a live verdict. --strict-warnings turns warnings into exit 1.",
        "docs": "references/runner-reference.md",
    },
    "test": {
        "kind": "CLI",
        "signature": "scripts/skilldev.py test SOURCE TESTS [--env FILE] [--timeout SECONDS] [--json] [--keep-remote] [--no-scan]",
        "summary": "Load runtime, source and tests in a live Virtuoso CIW via virtuoso-bridge-lite and run every vsdevTest; print PASS/FAIL records and a JSON report.",
        "examples": [
            "python scripts/skilldev.py test source.il source_tests.il --json",
            "python scripts/skilldev.py test source.il source_tests.il --timeout 60",
        ],
        "notes": "Timeout is per whole bridge request; all tests run in one vsdevRun(). On timeout/unknown outcome, do not retry; inspect and reconcile.",
        "docs": "references/runner-reference.md",
    },
    "api_lookup": {
        "kind": "helper",
        "signature": "scripts/api_lookup.py QUERY [--prefix|--regex|--description] [--limit N] [--json] [--finder-dir DIR]",
        "summary": "Search the local SKILL API Finder snapshot (api-finder/) for a Cadence function's syntax and description; falls back to a supplied .fnd tree.",
        "examples": [
            "python scripts/api_lookup.py schCheck",
            "python scripts/api_lookup.py dbOpen --prefix --limit 20",
            "python scripts/api_lookup.py '^sch.*Label$' --regex",
        ],
        "notes": "The public package ships no Finder data. Install a local snapshot with api_finder_store.py (--from-dir or --from-docker) first. It is IC 6.1.7 only and decrypted in memory; use the CIW Finder/installed docs for other releases or misses. Syntax keywords such as @optional are not functions.",
        "docs": "references/api-finder-first.md",
    },
    "api_finder_store": {
        "kind": "helper",
        "signature": "scripts/api_finder_store.py {discover | install --from-dir PATH | install --from-docker [CONTAINER] | info | encrypt SOURCE | decrypt DEST}",
        "summary": "Discover, install, inspect, re-encrypt or locally export the encrypted IC 6.1.7 SKILL API Finder snapshot. Public packages ship no Finder data; a user-uploaded tree or a Docker VM is the source.",
        "examples": [
            "python scripts/api_finder_store.py discover",
            "python scripts/api_finder_store.py install --from-docker",
            "python scripts/api_finder_store.py install --from-dir /path/to/doc/finder/SKILL",
            "python scripts/api_finder_store.py info",
            "python scripts/api_finder_store.py decrypt /tmp/vsd-api-finder-export",
        ],
        "notes": "The generated api-finder/ directory is local-only and gitignored. The default key is embedded in public source: encryption hides raw docs from casual browsing, not access control. Exported .fnd files are local maintenance only; do not commit them.",
        "docs": "references/api-finder-first.md",
    },
    "install-for-agent": {
        "kind": "helper",
        "signature": "scripts/install-for-agent.sh <skills-dir> [folder-name]",
        "summary": "Copy this Agent Skills directory into any host's skills directory; refuses to overwrite an existing installation.",
        "examples": [
            "sh scripts/install-for-agent.sh ~/.claude/skills",
            "sh scripts/install-for-agent.sh .dsh/skills",
        ],
        "notes": "Restart/reload the host skill list afterward. Hosts may use different skills directories.",
        "docs": "README.md",
    },
    "vsdevReset": {
        "kind": "harness",
        "signature": "vsdevReset()",
        "summary": "Clear all registered tests in the live Virtuoso process. The runner calls it before loading a new test file.",
        "examples": ["vsdevReset()"],
        "docs": "SKILL.md",
    },
    "vsdevTest": {
        "kind": "harness",
        "signature": "vsdevTest(name fn)",
        "summary": "Register a zero-argument test function object/symbol under NAME. NAME should be unique; tests run in registration order.",
        "examples": [
            'vsdevTest("add two integers" lambda(() vsdevEqual(myAdd(2 3) 5)))',
        ],
        "notes": "A normal return (including nil) is PASS. Use vsdevEqual/vsdevTrue/vsdevFail/error to make a test fail.",
        "docs": "references/testing-patterns.md",
    },
    "vsdevRun": {
        "kind": "harness",
        "signature": "vsdevRun()",
        "summary": "Run all registered tests and return (\"PASS\"|\"FAIL\" name message) records. The Python runner calls this last.",
        "examples": ["report = vsdevRun()"],
        "notes": "Catches ordinary SKILL errors, not hangs/sleeps/exit() or modal dialogs.",
        "docs": "SKILL.md",
    },
    "vsdevEqual": {
        "kind": "harness",
        "signature": "vsdevEqual(actual expected)",
        "summary": "Assert SKILL equal; on mismatch raises an error with expected and actual values.",
        "examples": ["vsdevEqual(myAdd(2 3) 5)"],
        "docs": "references/testing-patterns.md",
    },
    "vsdevTrue": {
        "kind": "harness",
        "signature": "vsdevTrue(value)",
        "summary": "Raise unless VALUE is non-nil. Remember only nil is false in SKILL (0 and \"\" are non-nil).",
        "examples": ["vsdevTrue(myReady())"],
        "docs": "references/testing-patterns.md",
    },
    "vsdevFail": {
        "kind": "harness",
        "signature": "vsdevFail(message)",
        "summary": "Unconditional failure with a caller-supplied message.",
        "examples": ['vsdevFail("should not reach this branch")'],
        "docs": "SKILL.md",
    },
    "vsdevError": {
        "kind": "harness",
        "signature": "vsdevError(fn)",
        "summary": "Pass only if calling the zero-argument FN raises a SKILL error; use for rejected-argument tests.",
        "examples": ['vsdevError(lambda(() myAdd(nil 1)))'],
        "notes": "It accepts any SKILL error; inspect errset.errset yourself if the message is part of the contract.",
        "docs": "references/testing-patterns.md",
    },
}


def _norm_name(value: str) -> str:
    return value.strip().strip("`").rstrip("()").casefold()


def find_function(name: str) -> Optional[Dict[str, Any]]:
    key = _norm_name(name)
    for candidate, entry in FUNCTIONS.items():
        if _norm_name(candidate) == key:
            return dict(entry, name=candidate)
    return None


def doc_files() -> List[Path]:
    files: List[Path] = []
    for name in ("SKILL.md", "README.md"):
        path = ROOT / name
        if path.is_file():
            files.append(path)
    refs = ROOT / "references"
    if refs.is_dir():
        files.extend(sorted(refs.glob("*.md")))
    return files


def search_docs(query: str, *, limit: int = 25) -> List[Dict[str, Any]]:
    """Return simple line matches with the nearest Markdown heading."""
    needle = query.casefold()
    results: List[Dict[str, Any]] = []
    for path in doc_files():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        heading = ""
        in_code_fence = False
        for lineno, line in enumerate(lines, 1):
            if line.startswith("```"):
                in_code_fence = not in_code_fence
            elif not in_code_fence and re.match(r"^#{1,6}\s", line):
                heading = line.lstrip("#").strip()
            if needle in line.casefold():
                text = re.sub(r"\s+", " ", line.strip())
                if len(text) > 260:
                    text = text[:240] + " ... " + text[-15:]
                results.append(
                    {
                        "file": str(path.relative_to(ROOT)),
                        "line": lineno,
                        "heading": heading,
                        "text": text,
                    }
                )
                if len(results) >= limit:
                    return results
    return results


def _print_function(entry: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        return
    print("%s  [%s]" % (entry["name"], entry.get("kind", "function")))
    if entry.get("signature"):
        print("  signature: " + entry["signature"])
    print("  " + entry["summary"])
    for example in entry.get("examples", []):
        print("  example: " + example)
    if entry.get("notes"):
        print("  note: " + entry["notes"])
    if entry.get("docs"):
        print("  docs: " + entry["docs"])


def _overview() -> str:
    return (
        "Virtuoso SKILL Forge local help (offline).\n"
        "Usage:\n"
        "  python scripts/skill_help.py                 # overview\n"
        "  python scripts/skill_help.py --list          # public names\n"
        "  python scripts/skill_help.py <name>          # function summary\n"
        "  python scripts/skill_help.py --search <text> # search skill docs\n"
        "  python scripts/skill_help.py <name> --json   # machine-readable\n"
        "\n"
        "Cadence SKILL API names/syntax: use scripts/api_lookup.py.\n"
        "Full operational constraints: README.md and references/universal-sop.md.\n"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Query this skill's CLI, harness and usage documentation offline."
    )
    parser.add_argument("name", nargs="?", help="function/command name or search text")
    parser.add_argument("--list", action="store_true", help="list all public names")
    parser.add_argument("--search", metavar="TEXT", help="search the skill's Markdown docs")
    parser.add_argument("--kind", choices=("CLI", "helper", "harness"), help="filter --list")
    parser.add_argument("--limit", type=int, default=25, help="maximum search matches")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("--limit must be positive", file=sys.stderr)
        return 2

    if args.list:
        entries = [
            (name, entry)
            for name, entry in FUNCTIONS.items()
            if not args.kind or entry.get("kind") == args.kind
        ]
        if args.json:
            print(json.dumps(
                {"count": len(entries),
                 "functions": [dict(entry, name=name) for name, entry in entries]},
                ensure_ascii=False, indent=2,
            ))
        else:
            for name, entry in entries:
                print("%-18s %-7s %s" % (name, entry.get("kind", ""), entry["summary"]))
        return 0

    if args.search:
        matches = search_docs(args.search, limit=args.limit)
        if args.json:
            print(json.dumps({"query": args.search, "count": len(matches), "matches": matches},
                             ensure_ascii=False, indent=2))
        else:
            for match in matches:
                print("%s:%d [%s]" % (match["file"], match["line"], match["heading"]))
                print("  " + match["text"])
        return 0 if matches else 1

    target = args.name
    if target:
        entry = find_function(target)
        if entry:
            _print_function(entry, args.json)
            return 0
        matches = search_docs(target, limit=args.limit)
        if args.json:
            print(json.dumps({"query": target, "count": len(matches), "matches": matches},
                             ensure_ascii=False, indent=2))
        else:
            print("No function named %r. Documentation matches:" % target)
            for match in matches:
                print("%s:%d [%s]" % (match["file"], match["line"], match["heading"]))
                print("  " + match["text"])
        return 0 if matches else 1

    if args.json:
        print(json.dumps(
            {"count": len(FUNCTIONS), "functions": list(FUNCTIONS)}, ensure_ascii=False, indent=2
        ))
    else:
        print(_overview(), end="")
        print("Functions/commands: " + ", ".join(FUNCTIONS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
