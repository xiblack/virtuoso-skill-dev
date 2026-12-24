#!/usr/bin/env python3
"""Search the encrypted/local Cadence SKILL API Finder database.

The skill does not ship API Finder data. After install, populate a local
encrypted snapshot from an uploaded doc/finder/SKILL tree or a Docker VM with
`scripts/api_finder_store.py install`. Lookups use ../api-finder/ and decrypt
in memory; the plaintext is not extracted by default. A directory of
<category>/*.fnd files also works for local development. If no snapshot is
installed yet, run the install helper, pass --finder-dir, or consult the
CIW's Tools > Finder.

Usage:
    python scripts/api_lookup.py schCheck
    python scripts/api_lookup.py dbOpen --prefix --limit 20
    python scripts/api_lookup.py '^sch.*Label$' --regex
    python scripts/api_lookup.py 'phase margin' --description
    python scripts/api_lookup.py schCheck --json
    python scripts/api_lookup.py schCheck --finder-dir /path/to/doc/finder/SKILL
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))
import api_finder_store  # noqa: E402  (sibling script)

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FINDER_DIR = SKILL_ROOT / "api-finder"

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def _iter_top_groups(text: str) -> Iterator[str]:
    """Yield top-level parenthesized groups from an .fnd file."""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == ";":
            newline = text.find("\n", i)
            i = n if newline < 0 else newline + 1
            continue
        if ch == '"':
            i = _skip_string(text, i)
            continue
        if ch != "(":
            i += 1
            continue

        start = i
        i += 1
        depth = 1
        in_string = False
        while i < n and depth:
            c = text[i]
            if in_string:
                if c == "\\" and i + 1 < n:
                    i += 2
                    continue
                if c == '"':
                    in_string = False
            else:
                if c == '"':
                    in_string = True
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
            i += 1
        if depth:
            break
        yield text[start:i]


def _skip_string(text: str, start: int) -> int:
    i = start + 1
    n = len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
        elif text[i] == '"':
            return i + 1
        else:
            i += 1
    return n


def _strings_in_group(group: str) -> List[str]:
    """Return the quoted strings of one Finder entry, unescape SKILL strings."""
    values: List[str] = []
    i, n = 1, len(group)
    while i < n:
        if group[i] != '"':
            i += 1
            continue
        i += 1
        chars: List[str] = []
        while i < n:
            c = group[i]
            if c == "\\" and i + 1 < n:
                nxt = group[i + 1]
                chars.append(_ESCAPES.get(nxt, "\\" + nxt))
                i += 2
                continue
            if c == '"':
                i += 1
                break
            chars.append(c)
            i += 1
        values.append("".join(chars))
    return values


def finder_files(root: Path) -> List[Path]:
    root = root.expanduser()
    if root.is_file() and root.suffix == ".fnd":
        return [root]
    return sorted(root.rglob("*.fnd")) if root.is_dir() else []


def encrypted_files(root: Path) -> List[Path]:
    root = root.expanduser()
    if root.is_file() and root.suffix == ".enc":
        return [root]
    return sorted(root.rglob("*.enc")) if root.is_dir() else []


def _add_entries(
    entries: List[Dict[str, Any]], text: str, file_ref: str, category: str
) -> None:
    for group in _iter_top_groups(text):
        strings = _strings_in_group(group)
        if not strings:
            continue
        names = [name.strip() for name in strings[0].split(",") if name.strip()]
        if not names:
            continue
        entries.append(
            {
                "names": names,
                "syntax": strings[1] if len(strings) > 1 else "",
                "description": " ".join(strings[2:]) if len(strings) > 2 else "",
                "category": category,
                "file": file_ref,
            }
        )


def load_entries(root: Path) -> List[Dict[str, Any]]:
    """Parse Finder entries from encrypted snapshots or plaintext .fnd files.

    If ROOT contains any .enc snapshot, those are used (the encrypted snapshot
    is canonical and the plaintext tree is only a development fallback).
    """
    entries: List[Dict[str, Any]] = []
    root = root.expanduser()
    for snapshot in encrypted_files(root):
        for name, data in api_finder_store.snapshot_files(snapshot).items():
            file_ref = name.replace("\\", "/")
            category = str(Path(file_ref).parent)
            if category == ".":
                category = ""
            _add_entries(
                entries,
                data.decode("utf-8", errors="replace"),
                file_ref,
                category,
            )
    if entries:
        return entries

    for path in finder_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for group in _iter_top_groups(text):
            strings = _strings_in_group(group)
            if not strings:
                continue
            names = [name.strip() for name in strings[0].split(",") if name.strip()]
            if not names:
                continue
            try:
                file_ref = str(path.relative_to(root)) if root.is_dir() else path.name
            except ValueError:
                file_ref = str(path)
            category = path.parent.name if root.is_dir() else ""
            entries.append(
                {
                    "names": names,
                    "syntax": strings[1] if len(strings) > 1 else "",
                    "description": " ".join(strings[2:]) if len(strings) > 2 else "",
                    "category": category,
                    "file": file_ref,
                }
            )
    return entries


def _compact(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def search_entries(
    entries: Iterable[Dict[str, Any]],
    query: str,
    *,
    prefix: bool = False,
    regex: bool = False,
    description: bool = False,
) -> Tuple[List[Dict[str, Any]], bool]:
    """Return (matches, exact_first_search_used).

    The default is exact-name match first, then case-insensitive substring on
    names if the exact match yields nothing. --prefix/--regex/--description
    switch to the explicit mode.
    """
    records = list(entries)
    if regex:
        pattern = re.compile(query, re.IGNORECASE)
        return [
            item
            for item in records
            if any(pattern.search(name) for name in item["names"])
            or (description and pattern.search(item["description"]))
        ], False
    if prefix:
        lowered = query.casefold()
        return [
            item for item in records
            if any(name.casefold().startswith(lowered) for name in item["names"])
        ], False
    if description:
        lowered = query.casefold()
        return [
            item
            for item in records
            if lowered in item["description"].casefold()
            or any(lowered in name.casefold() for name in item["names"])
        ], False

    lowered = query.casefold()
    exact = [
        item
        for item in records
        if any(name.casefold() == lowered for name in item["names"])
    ]
    if exact:
        return exact, True
    return [
        item
        for item in records
        if any(lowered in name.casefold() for name in item["names"])
    ], False


def _render(entries: List[Dict[str, Any]], query: str, root: Path, as_json: bool) -> None:
    if as_json:
        print(
            json.dumps(
                {
                    "query": query,
                    "finder_dir": str(root),
                    "count": len(entries),
                    "matches": entries,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    print("API Finder snapshot: %s" % root)
    print("query: %s   matches: %d" % (query, len(entries)))
    for item in entries:
        print()
        print(", ".join(item["names"]))
        syntax = _compact(item["syntax"])
        if syntax:
            print("  syntax: " + syntax)
        description = _compact(item["description"])
        if description:
            print("  " + description)
        print("  source: %s" % item["file"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search the encrypted (or plaintext dev) SKILL API Finder snapshot."
    )
    parser.add_argument("query", help="function name or search text")
    parser.add_argument(
        "--finder-dir",
        type=Path,
        default=DEFAULT_FINDER_DIR,
        help="directory or .enc snapshot (default: skill/api-finder)",
    )
    parser.add_argument("--prefix", action="store_true", help="prefix search on names")
    parser.add_argument("--regex", action="store_true", help="regular expression search on names")
    parser.add_argument(
        "--description",
        action="store_true",
        help="search names and descriptions as substrings",
    )
    parser.add_argument("--limit", type=int, default=20, help="maximum matches to print")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("--limit must be positive", file=sys.stderr)
        return 2
    root = Path(args.finder_dir).expanduser()
    files = finder_files(root)
    snapshots = encrypted_files(root)
    if not files and not snapshots:
        print(
            "No API Finder snapshot installed at %s. Run "
            "scripts/api_finder_store.py install --from-docker (or "
            "--from-dir <uploaded doc/finder/SKILL>), pass --finder-dir, or "
            "look it up in the live CIW's Tools > Finder."
            % root,
            file=sys.stderr,
        )
        return 2
    try:
        entries = load_entries(root)
    except (OSError, ValueError) as exc:
        print("API Finder snapshot error: %s" % exc, file=sys.stderr)
        return 2
    matches, _exact = search_entries(
        entries,
        args.query,
        prefix=args.prefix,
        regex=args.regex,
        description=args.description,
    )
    matches = matches[: args.limit]
    if not matches:
        print("No match for %r in %d entries (%s)" % (args.query, len(entries), root), file=sys.stderr)
        return 1
    _render(matches, args.query, root, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
