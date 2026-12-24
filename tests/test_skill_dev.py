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
api_lookup = _load_module("vb_test_api_lookup", SKILL_DIR / "scripts" / "api_lookup.py")
api_finder_store = _load_module(
    "vb_test_api_finder_store", SKILL_DIR / "scripts" / "api_finder_store.py"
)
skill_help = _load_module("vb_test_skill_help", SKILL_DIR / "scripts" / "skill_help.py")
API_LOOKUP = SKILL_DIR / "scripts" / "api_lookup.py"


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
        "scripts/skill_help.py",
        "scripts/api_lookup.py",
        "scripts/api_finder_store.py",
        "scripts/skilldev_runtime.il",
        "references/testing-patterns.md",
        "references/language-notes.md",
        "references/runner-reference.md",
        "references/api-packaging.md",
        "references/universal-sop.md",
        "references/api-finder-first.md",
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


def test_api_lookup_parses_entries_aliases_and_quoting(tmp_path):
    folder = tmp_path / "Demo"
    folder.mkdir()
    (folder / "demo.fnd").write_text(
        ';SKILL Language Functions\n'
        '("foo, bar"\n'
        '"foo( x_arg )\n'
        '=> t"\n'
        '"Does a thing with \\"quotes\\" and (parens).")\n',
        encoding="utf-8",
    )
    entries = api_lookup.load_entries(tmp_path)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["names"] == ["foo", "bar"]
    assert "foo(" in entry["syntax"]
    assert "quotes" in entry["description"]
    assert entry["file"] == "Demo/demo.fnd"

    matches, was_exact = api_lookup.search_entries(entries, "BAR")
    assert was_exact is True
    assert matches == [entries[0]]
    prefix_matches, _ = api_lookup.search_entries(entries, "fo", prefix=True)
    assert prefix_matches == [entries[0]]


def test_api_lookup_cli_uses_finder_dir_and_json(tmp_path):
    folder = tmp_path / "Demo"
    folder.mkdir()
    (folder / "demo.fnd").write_text(
        '("myApi"\n"myApi( x ) => t"\n"Returns t.")\n', encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, str(API_LOOKUP), "myApi", "--finder-dir", str(tmp_path), "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert payload["matches"][0]["names"] == ["myApi"]

    missing = subprocess.run(
        [sys.executable, str(API_LOOKUP), "noSuchApi", "--finder-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert missing.returncode == 1
    assert "No match" in missing.stderr


def test_skill_help_has_public_functions_and_doc_search():
    entry = skill_help.find_function("vsdevTest")
    assert entry is not None
    assert entry["kind"] == "harness"
    assert "zero-argument" in entry["summary"]
    matches = skill_help.search_docs("timeout", limit=5)
    assert matches
    assert all("file" in item and "line" in item for item in matches)


def test_skill_help_cli_json_returns_function_details():
    result = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts" / "skill_help.py"), "check", "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["name"] == "check"
    assert payload["kind"] == "CLI"


def test_api_finder_encrypted_roundtrip_and_tamper(tmp_path):
    source = tmp_path / "finder"
    (source / "Demo").mkdir(parents=True)
    (source / "Demo" / "demo.fnd").write_text(
        '("myApi"\n"myApi( x ) => t"\n"Returns t.")\n', encoding="utf-8"
    )
    snapshot = tmp_path / "demo.enc"
    info = api_finder_store.encrypt_snapshot(source, snapshot)
    assert snapshot.read_bytes().startswith(api_finder_store.MAGIC)
    assert info["header"]["file_count"] == 1
    files = api_finder_store.snapshot_files(snapshot)
    assert list(files) == ["Demo/demo.fnd"]
    assert api_lookup.load_entries(snapshot)[0]["names"] == ["myApi"]

    exported = tmp_path / "exported"
    written = api_finder_store.decrypt_snapshot(snapshot, exported)
    assert len(written) == 1
    assert written[0].read_text(encoding="utf-8").startswith('("myApi"')

    damaged = tmp_path / "damaged.enc"
    data = bytearray(snapshot.read_bytes())
    data[-1] ^= 1
    damaged.write_bytes(data)
    with pytest.raises(ValueError, match="authentication failed"):
        api_finder_store.snapshot_files(damaged)


def test_api_finder_install_from_uploaded_directory(tmp_path):
    source = tmp_path / "opt" / "IC617" / "doc" / "finder" / "SKILL"
    (source / "Core_SKILL").mkdir(parents=True)
    (source / "Core_SKILL" / "demo.fnd").write_text(
        '("myApi"\n"myApi( x ) => t"\n"Returns t.")\n', encoding="utf-8"
    )
    found = api_finder_store._walk_local_finder_trees(tmp_path)
    assert source in found

    output = tmp_path / "local-skill" / "api-finder" / "IC617.enc"
    info = api_finder_store.install_snapshot(source, output)
    assert info["header"]["file_count"] == 1
    manifest = api_finder_store.write_manifest(output, info["header"])
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    assert payload["entry_count"] == 1
    assert payload["local_only"] is True
    assert api_lookup.load_entries(output)[0]["names"] == ["myApi"]
    with pytest.raises(FileExistsError):
        api_finder_store.install_snapshot(source, output)
