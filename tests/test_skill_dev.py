"""Offline tests for the bundled virtuoso-skill-dev skill.

These checks do not connect to Virtuoso. The live layer is documented in
references/live-verification.md and exercised by running the CLI against a
licensed session.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT
SCRIPT = SKILL_DIR / "scripts" / "skilldev.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


skilldev = _load_module("vb_test_skill_dev", SCRIPT)


def test_scan_accepts_balanced_forms_with_comments_and_strings():
    text = """\
; a line comment with ( and )
/* a block comment with ( and " */
procedure(myPrefixEcho(x)
  strcat("(", x, ")")
) ; trailing comment with )
"""
    report = skilldev.scan_text(text)
    assert report["errors"] == []
    assert report["warnings"] == []
    assert [item["name"] for item in report["definitions"]] == ["myPrefixEcho"]


def test_scan_reports_unclosed_parenthesis():
    report = skilldev.scan_text("procedure(myPrefixBroken(x) plus(x 1)\n")
    assert [item["message"] for item in report["errors"]] == ["unclosed '('"]
    assert report["errors"][0]["line"] == 1
    assert report["errors"][0]["column"] == 10


def test_scan_reports_unmatched_closing_parenthesis():
    report = skilldev.scan_text("plus(1 2))\n")
    assert [item["message"] for item in report["errors"]] == [
        "unmatched closing parenthesis"
    ]
    assert report["errors"][0]["line"] == 1
    assert report["errors"][0]["column"] == 10


def test_scan_reports_unterminated_string_and_block_comment():
    string_report = skilldev.scan_text('printf("unterminated\\n')
    assert "unterminated string literal" in [
        item["message"] for item in string_report["errors"]
    ]

    comment_report = skilldev.scan_text("/* never closed\n")
    assert [item["message"] for item in comment_report["errors"]] == [
        "unterminated block comment"
    ]


def test_scan_warns_about_duplicate_procedure_definitions():
    report = skilldev.scan_text(
        "procedure(myPrefixFoo() 1)\nprocedure(myPrefixFoo() 2)\n"
    )
    assert report["errors"] == []
    assert len(report["warnings"]) == 1
    assert "appears more than once" in report["warnings"][0]["message"]
    assert "lines 1, 2" in report["warnings"][0]["message"]


def test_scan_warns_about_risky_calls_without_blocking():
    report = skilldev.scan_text(
        "procedure(myPrefixRisky()\n"
        '  exit(1)\n'
        "  system(\"true\")\n"
        "  ddDeleteObj(obj)\n"
        "  hiDisplayForm(form)\n"
        ")\n"
    )
    assert report["errors"] == []
    messages = "\n".join(item["message"] for item in report["warnings"])
    assert "exit()" in messages
    assert "shell commands" in messages
    assert "delete design data" in messages
    assert "GUI form" in messages


def test_scan_file_reports_unreadable_path(tmp_path):
    report = skilldev.scan_file(tmp_path / "missing.il")
    assert report["errors"]
    assert "cannot read file" in report["errors"][0]["message"]


def test_parse_records_decodes_pass_and_failure():
    output = (
        '(("PASS" "keeps in range" "") '
        '("FAIL" "rejects nil" "expected 3, got nil"))'
    )
    records = skilldev._parse_records(output)
    assert records == [
        {"name": "keeps in range", "status": "pass", "message": ""},
        {"name": "rejects nil", "status": "fail", "message": "expected 3, got nil"},
    ]


def test_parse_records_rejects_nil_and_malformed_values():
    with pytest.raises(skilldev.RunnerError, match="no test records"):
        skilldev._parse_records("nil")
    with pytest.raises(skilldev.RunnerError, match="malformed"):
        skilldev._parse_records("(nil)")
    with pytest.raises(skilldev.RunnerError, match="unknown record marker"):
        skilldev._parse_records('(("MAYBE" "name" ""))')


def test_remote_paths_are_unique_and_contiguous_per_run():
    first = skilldev._remote_paths("aaaaaaaaaaaa")
    second = skilldev._remote_paths("bbbbbbbbbbbb")
    assert set(first) == {"runtime", "source", "tests"}
    assert all(path.startswith("/tmp/vsd_") for path in first.values())
    assert all(path.endswith(".il") for path in first.values())
    assert len(set(first.values())) == 3
    assert set(first.values()).isdisjoint(second.values())


def test_bundled_example_il_files_are_static_clean():
    files = sorted((SKILL_DIR / "examples").rglob("*.il"))
    assert len(files) >= 4
    for path in files:
        report = skilldev.scan_file(path)
        assert report["errors"] == [], (path, report["errors"])
        assert report["warnings"] == [], (path, report["warnings"])


def test_skill_frontmatter_and_required_resources_exist():
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    frontmatter = text.split("---", 2)[1]
    assert "\nname: virtuoso-skill-dev\n" in frontmatter
    assert "\ndescription: " in frontmatter
    for relative in (
        "README.md",
        "LICENSE",
        "scripts/skilldev.py",
        "scripts/skilldev_runtime.il",
        "scripts/install-for-agent.sh",
        "references/testing-patterns.md",
        "references/language-notes.md",
        "references/runner-reference.md",
        "references/api-packaging.md",
        "references/live-verification.md",
    ):
        assert (SKILL_DIR / relative).is_file(), relative


def test_check_cli_json_reports_clean_example():
    example = SKILL_DIR / "examples" / "clamp" / "clamp.il"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "check", str(example), "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "passed"
    assert payload["summary"] == {
        "files": 1,
        "errors": 0,
        "warnings": 0,
        "definitions": 1,
    }


def test_check_cli_blocks_on_static_error(tmp_path):
    broken = tmp_path / "broken.il"
    broken.write_text("procedure(myPrefixBroken(x) plus(x 1)\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "check", str(broken)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert "unclosed '('" in result.stdout


def test_check_cli_strict_warnings_fails_on_risky_call(tmp_path):
    risky = tmp_path / "risky.il"
    risky.write_text("procedure(myPrefixRisky() exit(1))\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "check", str(risky), "--strict-warnings"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert "exit()" in result.stdout


def test_install_script_copies_skill_and_refuses_overwrite(tmp_path):
    installer = SKILL_DIR / "scripts" / "install-for-agent.sh"
    target_root = tmp_path / "skills"
    first = subprocess.run(
        ["sh", str(installer), str(target_root)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert first.returncode == 0, first.stderr
    installed = target_root / "virtuoso-skill-dev"
    assert (installed / "SKILL.md").is_file()
    assert (installed / "scripts" / "skilldev.py").is_file()
    assert not (installed / "api-finder").exists()

    second = subprocess.run(
        ["sh", str(installer), str(target_root)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert second.returncode == 1
    assert "refusing to overwrite" in second.stderr
