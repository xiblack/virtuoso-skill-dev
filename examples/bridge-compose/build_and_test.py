#!/usr/bin/env python3
"""Example: compose SKILL (.il) source & tests by reusing virtuoso-bridge-lite's
SKILL API builders, then statically verify them with skilldev.py.

Usage:
    python examples/bridge-compose/build_and_test.py [--out-dir DIR]
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile

from virtuoso_bridge.virtuoso.basic.composition import (
    compose_skill_script,
    protected_skill,
)
from virtuoso_bridge.virtuoso.ops import (
    close_current_cellview,
    open_cell_view,
    q,
    require_view_skill,
)


def render_source_il(lib: str = "analogLib", cell: str = "res", view: str = "symbol") -> str:
    """Build a read-only SKILL procedure using virtuoso-bridge-lite's ops library."""
    body = compose_skill_script(
        [
            require_view_skill(lib, cell, view),
            open_cell_view(lib, cell, view=view, mode="r"),
            protected_skill(
                "list(cv~>libName cv~>cellName cv~>viewName)",
                close_current_cellview(),
            ),
        ]
    )
    return (
        ";;; Generated via virtuoso-bridge-lite SKILL API builders.\n"
        "procedure(demoBridgeReadCell()\n"
        "  let((cv)\n"
        f"{body}\n"
        "  )\n"
        ")\n"
    )


def render_tests_il(lib: str = "analogLib", cell: str = "res", view: str = "symbol") -> str:
    """Build the matching vsdevTest suite using virtuoso-bridge-lite's q() helper."""
    expected = f"list({q(lib)} {q(cell)} {q(view)})"
    return (
        ";;; Tests for demoBridgeReadCell (generated via virtuoso-bridge-lite).\n"
        'vsdevTest("reads cell metadata via bridge-composed SKILL"\n'
        f"  lambda(() vsdevEqual(demoBridgeReadCell() {expected})))\n"
    )


def generate(out_dir: Path, *, lib: str = "analogLib", cell: str = "res", view: str = "symbol") -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    source = out_dir / "bridge_read.il"
    tests = out_dir / "bridge_read_tests.il"
    source.write_text(render_source_il(lib, cell, view), encoding="utf-8")
    tests.write_text(render_tests_il(lib, cell, view), encoding="utf-8")
    return source, tests


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate and check bridge-composed SKILL files.")
    parser.add_argument("--out-dir", type=Path, help="directory to write generated .il files")
    args = parser.parse_args()

    skill_root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(skill_root / "scripts"))
    import skilldev  # noqa: E402

    if args.out_dir:
        source, tests = generate(args.out_dir)
        return skilldev.main(["check", str(source), str(tests), "--strict-warnings"])

    with tempfile.TemporaryDirectory(prefix="vsd_bridge_compose_") as tmp:
        source, tests = generate(Path(tmp))
        return skilldev.main(["check", str(source), str(tests), "--strict-warnings"])


if __name__ == "__main__":
    raise SystemExit(main())
