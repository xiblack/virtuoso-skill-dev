#!/usr/bin/env python3
"""Virtuoso SKILL Forge -- offline checks and a live SKILL test runner.

The runner talks to Cadence Virtuoso through virtuoso-bridge-lite.  It never
edits a cellview or runs a simulation by itself: it uploads the runtime,
source and test files to a unique /tmp path, load()s them in the selected
Virtuoso process, calls a small in-Virtuoso harness, and reports the results.

Usage:
    python skilldev.py check source.il tests.il
    python skilldev.py test source.il tests.il --json

Exit codes:
    0  success (checks clean, or all tests passed)
    1  test failure (or static errors / strict warnings)
    2  runner, connection, load, scan or protocol error

Only Python's standard library and an installed virtuoso-bridge package are
required.  No third-party parser or linter is used.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shlex
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "0.4.1"
SCHEMA_VERSION = 1
RUNTIME_PATH = Path(__file__).resolve().with_name("skilldev_runtime.il")

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_ERROR = 2

def _call_pattern(names_regex: str) -> re.Pattern:
    """Match both C-style `name(` and Lisp-style `(name ...)` / `(name)` calls."""
    return re.compile(
        r"(?:\b(?:%s)\s*\(|\(\s*(?:%s)(?=\s|\)|$))" % (names_regex, names_regex)
    )


# Calls that deserve a human look before running arbitrary code in a shared
# CIW.  They are warnings only: a test of a GUI helper or a mutation workflow
# may legitimately contain them.
RISKY_CALLS: Sequence[Tuple[re.Pattern, str]] = (
    (
        _call_pattern(r"exit"),
        "exit() can terminate the selected Virtuoso process",
    ),
    (
        _call_pattern(r"hiForm|hiDisplayForm|hiCreateForm|hiCreateAppForm|hiShowForm"),
        "a GUI form can block the CIW until a human dismisses it",
    ),
    (
        _call_pattern(r"dbDelete\w*|ddDelete\w*|ddPurge\w*|deleteFile|deleteDir"),
        "can delete design data or files; make sure the test owns the target",
    ),
    (
        _call_pattern(r"system|sh|ipcBeginProcess"),
        "can run shell commands or spawn processes with the user's permissions",
    ),
    (
        _call_pattern(r"maeRunSimulation|maeOpenSetup|createNetlist|saveCurrentCellview"),
        "can start expensive EDA work or save/modify design state",
    ),
)

PROCEDURE_RE = re.compile(r"\bprocedure\s*\(\s*([^\s()]+)")
DEFUN_RE = re.compile(r"\(\s*defun\s+([^\s()]+)")


# ---------------------------------------------------------------------------
# Static checks
# ---------------------------------------------------------------------------


def _mask_source(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Blank comments/strings while preserving parens and line numbers.

    This is deliberately a small lexer, not a SKILL parser.  It catches the
    failures that a live load() does not reliably report: an unclosed form at
    EOF, an unterminated string, and an unmatched closing parenthesis.
    """
    out: List[str] = []
    errors: List[Dict[str, Any]] = []
    stack: List[Tuple[int, int]] = []
    i, n = 0, len(text)
    line, col = 1, 1

    def error(at_line: int, at_col: int, message: str) -> None:
        errors.append({"line": at_line, "column": at_col, "message": message})

    while i < n:
        ch = text[i]

        if ch == "\n":
            out.append("\n")
            line += 1
            col = 1
            i += 1
            continue

        if ch == ";":
            while i < n and text[i] != "\n":
                i += 1
                col += 1
            continue

        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            start_line, start_col = line, col
            out.extend((" ", " "))
            i += 2
            col += 2
            closed = False
            while i < n:
                if text.startswith("*/", i):
                    out.extend((" ", " "))
                    i += 2
                    col += 2
                    closed = True
                    break
                current = text[i]
                if current == "\n":
                    out.append("\n")
                    line += 1
                    col = 1
                else:
                    out.append(" ")
                    col += 1
                i += 1
            if not closed:
                error(start_line, start_col, "unterminated block comment")
            continue

        if ch == '"':
            start_line, start_col = line, col
            out.append(" ")
            i += 1
            col += 1
            closed = False
            while i < n:
                current = text[i]
                if current == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "\n":
                        out.append("\n")
                        line += 1
                        col = 1
                    else:
                        out.extend((" ", " "))
                        col += 2
                    i += 2
                    continue
                if current == '"':
                    out.append(" ")
                    i += 1
                    col += 1
                    closed = True
                    break
                if current == "\n":
                    out.append("\n")
                    line += 1
                    col = 1
                else:
                    out.append(" ")
                    col += 1
                i += 1
            if not closed:
                error(start_line, start_col, "unterminated string literal")
            continue

        if ch == "(":
            stack.append((line, col))
            out.append("(")
            i += 1
            col += 1
            continue

        if ch == ")":
            out.append(")")
            i += 1
            col += 1
            if stack:
                stack.pop()
            else:
                error(line, col - 1, "unmatched closing parenthesis")
            continue

        out.append(ch)
        i += 1
        col += 1

    for opened_line, opened_col in stack:
        error(opened_line, opened_col, "unclosed '('")

    errors.sort(key=lambda item: (item["line"], item["column"], item["message"]))
    return "".join(out), errors


def _definitions(masked: str) -> List[Dict[str, Any]]:
    found: List[Tuple[int, int, str]] = []
    for regex in (PROCEDURE_RE, DEFUN_RE):
        for match in regex.finditer(masked):
            found.append((match.start(), match.start(1), match.group(1)))
    found.sort()
    definitions: List[Dict[str, Any]] = []
    for start, _, name in found:
        definitions.append(
            {"name": name, "line": masked.count("\n", 0, start) + 1}
        )
    return definitions


def scan_text(text: str) -> Dict[str, Any]:
    """Return a JSON-friendly static scan report for SKILL source text."""
    masked, errors = _mask_source(text)
    definitions = _definitions(masked)

    warnings: List[Dict[str, Any]] = []
    by_name: Dict[str, List[Dict[str, Any]]] = {}
    for definition in definitions:
        by_name.setdefault(definition["name"], []).append(definition)
    for name, occurrences in by_name.items():
        if len(occurrences) > 1:
            lines = ", ".join(str(item["line"]) for item in occurrences)
            warnings.append(
                {
                    "line": occurrences[1]["line"],
                    "column": 1,
                    "message": "definition %r appears more than once (lines %s); "
                    "the later load overwrites the earlier one"
                    % (name, lines),
                }
            )

    for regex, reason in RISKY_CALLS:
        for match in regex.finditer(masked):
            warnings.append(
                {
                    "line": masked.count("\n", 0, match.start()) + 1,
                    "column": match.start() - masked.rfind("\n", 0, match.start()),
                    "message": "review %s: %s" % (match.group(0).strip(), reason),
                }
            )

    warnings.sort(key=lambda item: (item["line"], item["column"], item["message"]))
    return {
        "errors": errors,
        "warnings": warnings,
        "definitions": definitions,
        "lines": text.count("\n") + (0 if text.endswith("\n") or not text else 1),
        "characters": len(text),
    }


def scan_file(path: Path) -> Dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return {
            "path": str(path),
            "errors": [{"line": 0, "column": 0, "message": "cannot read file: %s" % exc}],
            "warnings": [],
            "definitions": [],
            "lines": 0,
            "characters": 0,
        }
    report = scan_text(text)
    report["path"] = str(path)
    return report


def _issue_text(path: str, issue: Dict[str, Any], level: str) -> str:
    line = issue.get("line", 0)
    column = issue.get("column", 0)
    location = "%s:%s:%s" % (path, line, column) if line else path
    return "%s: %s: %s" % (location, level, issue.get("message", ""))


# ---------------------------------------------------------------------------
# Bridge / test runner
# ---------------------------------------------------------------------------


class RunnerError(Exception):
    """A failure before the test results were obtained."""

    def __init__(self, message: str, *, uncertain: bool = False, phase: str = "") -> None:
        super().__init__(message)
        self.uncertain = uncertain
        self.phase = phase


def _clip(text: Any, limit: int = 4000) -> str:
    value = str(text)
    if len(value) <= limit:
        return value
    return value[: limit - 40] + "\n...[truncated]...\n" + value[-20:]


def _result_errors(result: Any) -> str:
    errors = getattr(result, "errors", None) or []
    if errors:
        return _clip(" | ".join(str(item) for item in errors))
    return _clip("%s: %s" % (getattr(result, "status", "unknown"), getattr(result, "output", "")))


def _looks_like_timeout(result: Any) -> bool:
    text = " ".join(str(item) for item in (getattr(result, "errors", None) or [])).lower()
    metadata = getattr(result, "metadata", None) or {}
    return (
        "timeout" in text
        or "timed out" in text
        or metadata.get("outcome") == "unknown"
        or metadata.get("outcome") == "uncertain"
    )


def _require_ok(result: Any, phase: str) -> None:
    if getattr(result, "ok", False):
        return
    uncertain = _looks_like_timeout(result)
    suffix = ""
    if uncertain:
        suffix = (
            " The request may still be running in Virtuoso. Do not resend it; "
            "inspect the CIW and reconcile the outcome first."
        )
    raise RunnerError(
        "%s failed: %s%s" % (phase, _result_errors(result), suffix),
        uncertain=uncertain,
        phase=phase,
    )


def _load_remote(client: Any, remote_path: str, timeout: float, phase: str) -> Any:
    """Load a remote .il file using the bridge's log-augmenting wrapper.

    The wrapper reports the real *Error* message from CDS.log instead of only
    load's line number.  Use execute_skill directly with retry_connect=False so
    a load with top-level side effects is never replayed after a lost reply.
    """
    try:
        from virtuoso_bridge.virtuoso.basic.bridge import _load_il_skill

        skill = _load_il_skill(remote_path)
    except Exception:
        escaped = remote_path.replace("\\", "\\\\").replace('"', '\\"')
        skill = 'load("%s")' % escaped
    result = client.execute_skill(skill, timeout=timeout, retry_connect=False)
    _require_ok(result, phase)
    return result


def _parse_sexpr_fallback(text: str) -> Any:
    """Minimal pure-Python S-expression parser fallback for vsdevRun() output."""
    _escapes = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
    i, n = 0, len(text)

    def skip_ws() -> None:
        nonlocal i
        while i < n and text[i].isspace():
            i += 1

    def parse_value() -> Any:
        nonlocal i
        skip_ws()
        if i >= n:
            raise ValueError("unexpected end of S-expression")
        ch = text[i]
        if ch == "(":
            i += 1
            items: List[Any] = []
            while True:
                skip_ws()
                if i >= n:
                    raise ValueError("unclosed '(' in S-expression")
                if text[i] == ")":
                    i += 1
                    return items
                items.append(parse_value())
        if ch == ")":
            raise ValueError("unexpected ')' in S-expression")
        if ch == '"':
            i += 1
            chars: List[str] = []
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    chars.append(_escapes.get(nxt, nxt))
                    i += 2
                    continue
                if c == '"':
                    i += 1
                    return "".join(chars)
                chars.append(c)
                i += 1
            raise ValueError("unterminated string in S-expression")
        start = i
        while i < n and not text[i].isspace() and text[i] not in "()\"":
            i += 1
        atom = text[start:i]
        if atom == "nil":
            return None
        if atom == "t":
            return True
        return atom

    value = parse_value()
    skip_ws()
    if i != n:
        raise ValueError("trailing characters in S-expression")
    return value


def _parse_sexpr(text: str) -> Any:
    try:
        from virtuoso_bridge.virtuoso.skill_output import parse_sexpr
    except Exception:
        return _parse_sexpr_fallback(text)
    return parse_sexpr(text)


def _parse_records(output: str) -> List[Dict[str, str]]:
    raw = (output or "").strip()
    if raw == "nil" or not raw:
        raise RunnerError(
            "Virtuoso returned no test records; no tests were registered, or "
            "vsdevRun() did not run",
            phase="run",
        )
    try:
        value = _parse_sexpr(raw)
    except Exception as exc:
        raise RunnerError("cannot parse vsdevRun() output: %s" % exc, phase="run")
    if not isinstance(value, list) or not value:
        raise RunnerError(
            "vsdevRun() returned an unexpected value: %s" % _clip(raw, 500), phase="run"
        )

    records: List[Dict[str, str]] = []
    for row in value:
        if not isinstance(row, list) or len(row) < 3:
            raise RunnerError(
                "vsdevRun() returned a malformed record: %s" % _clip(repr(row), 500),
                phase="run",
            )
        marker, name, message = row[0], row[1], row[2]
        if marker not in ("PASS", "FAIL"):
            raise RunnerError(
                "vsdevRun() returned an unknown record marker: %s" % _clip(repr(marker), 100),
                phase="run",
            )
        records.append(
            {
                "name": str(name),
                "status": "pass" if marker == "PASS" else "fail",
                "message": str(message) if message is not None else "",
            }
        )
    return records


def _remote_paths(run_id: str, dep_count: int = 0) -> Dict[str, str]:
    stem = "/tmp/vsd_%s" % run_id
    paths = {
        "runtime": stem + "_runtime.il",
        "source": stem + "_source.il",
        "tests": stem + "_tests.il",
    }
    for idx in range(dep_count):
        paths["dep%d" % idx] = "%s_dep%d.il" % (stem, idx)
    return paths


def _cleanup(client: Any, remote: Iterable[str], timeout: float) -> Optional[str]:
    paths = list(remote)
    if not paths:
        return None
    command = "rm -f " + " ".join(shlex.quote(path) for path in paths)
    try:
        result = client.run_shell_command(command, timeout=timeout)
    except Exception as exc:  # cleanup is best effort; never hide the test result
        return "cleanup failed: %s" % exc
    if not getattr(result, "ok", False):
        return "cleanup failed: %s" % _result_errors(result)
    return None


def _client_from_args(args: argparse.Namespace) -> Any:
    try:
        from virtuoso_bridge import VirtuosoClient
    except ImportError as exc:  # pragma: no cover - depends on the caller's install
        raise RunnerError(
            "virtuoso_bridge is not importable. Use the project's virtualenv "
            "(or pip install virtuoso-bridge). Original error: %s" % exc,
            phase="setup",
        )

    if args.env:
        try:
            from virtuoso_bridge.env import set_runtime_env_file

            set_runtime_env_file(args.env)
        except Exception as exc:
            raise RunnerError(
                "cannot use --env %s: %s" % (args.env, exc), phase="setup"
            )
    try:
        return VirtuosoClient.from_env(timeout=args.timeout, log_to_ciw=False)
    except Exception as exc:
        raise RunnerError(
            "cannot create a Virtuoso bridge client: %s" % exc, phase="setup"
        )


def _extra_loads(args: argparse.Namespace) -> List[Path]:
    return list(getattr(args, "load", None) or [])


def _upload_all(
    args: argparse.Namespace,
    client: Any,
    remote: Dict[str, str],
    uploaded: List[str],
) -> None:
    extra = _extra_loads(args)
    items: List[Tuple[str, Path]] = [("runtime", RUNTIME_PATH)]
    for idx, dep_path in enumerate(extra):
        items.append(("dep%d" % idx, dep_path.resolve()))
    items.append(("source", args.source.resolve()))
    items.append(("tests", args.tests.resolve()))

    for role, path in items:
        if not path.is_file():
            raise RunnerError("%s file not found: %s" % (role, path), phase="upload")
        try:
            result = client.upload_file(str(path), remote[role], timeout=args.timeout)
        except Exception as exc:
            raise RunnerError(
                "upload of %s failed: %s" % (role, exc), phase="upload"
            )
        _require_ok(result, "upload %s" % role)
        uploaded.append(remote[role])


def run_live_test(
    args: argparse.Namespace,
    *,
    scan_reports: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[int, Dict[str, Any]]:
    extra = _extra_loads(args)
    run_id = uuid.uuid4().hex[:12]
    remote = _remote_paths(run_id, dep_count=len(extra))
    report: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool": "virtuoso-skill-dev",
        "version": VERSION,
        "run_id": run_id,
        "status": "error",
        "source": str(args.source),
        "tests": str(args.tests),
        "timeout_seconds": args.timeout,
        "summary": {"total": 0, "passed": 0, "failed": 0},
        "results": [],
        "error": None,
        "uncertain": False,
        "warnings": [],
        "remote_files": [],
        "cleanup": "not-needed",
    }
    if extra:
        report["loads"] = [str(p) for p in extra]
    if scan_reports is not None:
        for item in scan_reports:
            report["warnings"].extend(
                _issue_text(item["path"], warning, "warning")
                for warning in item.get("warnings", [])
            )

    client = None
    uploaded: List[str] = []
    uncertain = False
    try:
        client = _client_from_args(args)
        report["remote_files"] = uploaded
        _upload_all(args, client, remote, uploaded)

        _load_remote(client, remote["runtime"], args.timeout, "load runtime")
        reset = client.execute_skill("vsdevReset()", timeout=args.timeout, retry_connect=False)
        _require_ok(reset, "reset harness")
        for idx in range(len(extra)):
            _load_remote(client, remote["dep%d" % idx], args.timeout, "load dep%d" % idx)
        _load_remote(client, remote["source"], args.timeout, "load source")
        _load_remote(client, remote["tests"], args.timeout, "load tests")

        result = client.execute_skill("vsdevRun()", timeout=args.timeout, retry_connect=False)
        _require_ok(result, "run tests")
        records = _parse_records(result.output)
        passed = sum(1 for item in records if item["status"] == "pass")
        failed = len(records) - passed
        report["results"] = records
        report["summary"] = {"total": len(records), "passed": passed, "failed": failed}
        report["status"] = "passed" if failed == 0 else "failed"
        if failed:
            report["error"] = "%d of %d tests failed" % (failed, len(records))
        return (EXIT_OK if failed == 0 else EXIT_FAILED), report
    except RunnerError as exc:
        uncertain = exc.uncertain
        report["status"] = "error"
        report["error"] = str(exc)
        report["uncertain"] = exc.uncertain
        if exc.phase:
            report["phase"] = exc.phase
        return EXIT_ERROR, report
    except Exception as exc:  # keep an unknown exception from looking like a failure
        report["status"] = "error"
        report["error"] = "unexpected runner error: %s: %s" % (type(exc).__name__, exc)
        report["uncertain"] = True
        uncertain = True
        return EXIT_ERROR, report
    finally:
        cleanup_note: Optional[str] = None
        if client is not None and uploaded and not args.keep_remote:
            if uncertain:
                report["cleanup"] = "skipped (outcome unknown; do not queue more work)"
            else:
                cleanup_note = _cleanup(client, uploaded, min(args.timeout, 15.0))
                report["cleanup"] = cleanup_note or "removed"
        elif uploaded and args.keep_remote:
            report["cleanup"] = "kept (--keep-remote)"
        if cleanup_note:
            report["warnings"].append(cleanup_note)


def _print_json(value: Dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _print_live_human(report: Dict[str, Any]) -> None:
    print("Virtuoso SKILL Forge %s  run %s" % (VERSION, report["run_id"]))
    print("  source: %s" % report["source"])
    print("  tests : %s" % report["tests"])
    for message in report.get("warnings", []):
        print("  WARN: %s" % message)
    if report["status"] in ("passed", "failed"):
        for item in report["results"]:
            if item["status"] == "pass":
                print("  PASS  %s" % item["name"])
            else:
                print("  FAIL  %s" % item["name"])
                if item["message"]:
                    print("        %s" % _clip(item["message"], 1000).replace("\n", "\n        "))
        summary = report["summary"]
        print(
            "  Result: %s (%d passed, %d failed, %d total)"
            % (
                "PASS" if report["status"] == "passed" else "FAIL",
                summary["passed"],
                summary["failed"],
                summary["total"],
            )
        )
    else:
        print("  ERROR: %s" % report.get("error"))
        if report.get("remote_files") and report.get("cleanup", "").startswith("skipped"):
            print("  Remote files were kept at: %s" % ", ".join(report["remote_files"]))
        if report.get("uncertain"):
            print(
                "  Outcome is uncertain: do not rerun blindly. Inspect the CIW and "
                "reconcile the outstanding request first."
            )
        else:
            print("  No test verdict was produced; fix the reported phase and rerun.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _cmd_check(args: argparse.Namespace) -> int:
    reports = [scan_file(path) for path in args.files]
    error_count = sum(len(item["errors"]) for item in reports)
    warning_count = sum(len(item["warnings"]) for item in reports)

    if args.json:
        _print_json(
            {
                "schema_version": SCHEMA_VERSION,
                "tool": "virtuoso-skill-dev",
                "version": VERSION,
                "status": "failed"
                if error_count or (args.strict_warnings and warning_count)
                else "passed",
                "files": reports,
                "summary": {
                    "files": len(reports),
                    "errors": error_count,
                    "warnings": warning_count,
                    "definitions": sum(len(item["definitions"]) for item in reports),
                },
            }
        )
    else:
        for item in reports:
            path = item["path"]
            print("%s: %d definition(s), %d error(s), %d warning(s)"
                  % (path, len(item["definitions"]), len(item["errors"]), len(item["warnings"])))
            for error in item["errors"]:
                print("  " + _issue_text(path, error, "error"))
            for warning in item["warnings"]:
                print("  " + _issue_text(path, warning, "warning"))
            if args.verbose:
                for definition in item["definitions"]:
                    print("  definition %s at line %s" % (definition["name"], definition["line"]))
        print(
            "Result: %s (%d file(s), %d error(s), %d warning(s))"
            % (
                "FAIL" if error_count or (args.strict_warnings and warning_count) else "PASS",
                len(reports),
                error_count,
                warning_count,
            )
        )

    if error_count or (args.strict_warnings and warning_count):
        return EXIT_FAILED
    return EXIT_OK


def _cmd_test(args: argparse.Namespace) -> int:
    source = args.source
    tests = args.tests
    extra = _extra_loads(args)
    reports: List[Dict[str, Any]] = []
    scan_errors: List[str] = []
    if not args.no_scan:
        for path in (*extra, source, tests):
            if not path.is_file():
                message = "file not found: %s" % path
                if args.json:
                    _print_json(
                        {
                            "schema_version": SCHEMA_VERSION,
                            "tool": "virtuoso-skill-dev",
                            "version": VERSION,
                            "status": "error",
                            "error": message,
                            "errors": [message],
                            "uncertain": False,
                            "source": str(source),
                            "tests": str(tests),
                        }
                    )
                else:
                    print("error: " + message, file=sys.stderr)
                return EXIT_ERROR
            report = scan_file(path)
            reports.append(report)
            scan_errors.extend(
                _issue_text(report["path"], error, "error") for error in report["errors"]
            )
        if scan_errors:
            for message in scan_errors:
                print(message, file=sys.stderr)
            print(
                "Static check failed; no live request was sent. Fix these, or use "
                "--no-scan only after reviewing a suspected false positive.",
                file=sys.stderr,
            )
            if args.json:
                _print_json(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "tool": "virtuoso-skill-dev",
                        "version": VERSION,
                        "status": "error",
                        "error": "static check failed",
                        "uncertain": False,
                        "errors": scan_errors,
                        "warnings": [
                            _issue_text(item["path"], warning, "warning")
                            for item in reports
                            for warning in item.get("warnings", [])
                        ],
                        "source": str(source),
                        "tests": str(tests),
                    }
                )
            return EXIT_ERROR

    code, report = run_live_test(args, scan_reports=reports)
    if args.json:
        _print_json(report)
    else:
        _print_live_human(report)
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skilldev.py",
        description="Offline checks and live tests for Cadence Virtuoso SKILL.",
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser(
        "check",
        help="statically check .il files (delimiters, definitions, risky calls)",
    )
    check.add_argument("files", nargs="+", type=Path)
    check.add_argument("--json", action="store_true", help="print one JSON object")
    check.add_argument(
        "--strict-warnings",
        action="store_true",
        help="return 1 when warnings are present",
    )
    check.add_argument("-v", "--verbose", action="store_true", help="list definitions")
    check.set_defaults(func=_cmd_check)

    test = sub.add_parser(
        "test",
        help="load SOURCE and TESTS in a live Virtuoso and run registered tests",
    )
    test.add_argument("source", type=Path)
    test.add_argument("tests", type=Path)
    test.add_argument(
        "--load",
        action="append",
        default=[],
        type=Path,
        metavar="FILE",
        help="extra .il dependency file to scan and load before SOURCE (repeatable)",
    )
    test.add_argument("--env", metavar="FILE", help="explicit virtuoso-bridge .env file")
    test.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="seconds per bridge request (default: 30; must be positive and finite)",
    )
    test.add_argument("--json", action="store_true", help="print one JSON object")
    test.add_argument(
        "--keep-remote",
        action="store_true",
        help="leave the uploaded /tmp files and print their paths in the report",
    )
    test.add_argument(
        "--no-scan",
        action="store_true",
        help="skip the offline scan after reviewing any findings",
    )
    test.set_defaults(func=_cmd_test)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "test":
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            parser.error("--timeout must be a positive finite number of seconds")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
