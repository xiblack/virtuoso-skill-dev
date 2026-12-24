"""Offline tests for the bundled virtuoso-skill-dev skill.

These checks do not connect to Virtuoso. The live layer is documented in
references/live-verification.md and exercised by running the CLI against a
licensed session.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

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
        "  exit(1)\n"
        '  system("true")\n'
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


def test_scan_warns_about_lisp_style_risky_calls_without_false_positives():
    report = skilldev.scan_text(
        "(defun myPrefixLispRisky ()\n"
        "  (exit)\n"
        '  (system "true")\n'
        "  (ddDeleteObj obj)\n"
        "  (hiDisplayForm form)\n"
        "  (myexit 1)\n"
        "  (exit_helper 1)\n"
        ")\n"
    )
    assert report["errors"] == []
    assert len(report["warnings"]) == 4
    messages = "\n".join(item["message"] for item in report["warnings"])
    assert "exit()" in messages
    assert "shell commands" in messages
    assert "delete design data" in messages
    assert "GUI form" in messages


def test_scan_file_reports_unreadable_path(tmp_path):
    report = skilldev.scan_file(tmp_path / "missing.il")
    assert report["errors"]
    assert "cannot read file" in report["errors"][0]["message"]


def test_runtime_il_is_static_clean_and_vsdev_error_checks_errset_directly():
    runtime = SKILL_DIR / "scripts" / "skilldev_runtime.il"
    report = skilldev.scan_file(runtime)
    assert report["errors"] == []
    assert report["warnings"] == []
    names = {item["name"] for item in report["definitions"]}
    assert {
        "vsdevReset",
        "vsdevTest",
        "vsdevEqual",
        "vsdevNear",
        "vsdevTrue",
        "vsdevFail",
        "vsdevError",
        "vsdevErrorMatch",
        "vsdevRun",
    }.issubset(names)
    text = runtime.read_text(encoding="utf-8")
    assert "car(errset(" not in text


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


def test_load_remote_reuses_bridge_ops_q_on_fallback():
    captured = []

    class _StubClient:
        def execute_skill(self, expr, timeout=30.0, retry_connect=True):
            captured.append((expr, timeout, retry_connect))
            return _ok()

    import virtuoso_bridge.virtuoso.basic.bridge as bridge_mod

    orig = bridge_mod._load_il_skill
    bridge_mod._load_il_skill = None
    try:
        skilldev._load_remote(_StubClient(), '/tmp/a"b.il', 15.0, "load source")
    finally:
        bridge_mod._load_il_skill = orig

    assert captured == [('load("/tmp/a\\"b.il")', 15.0, False)]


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

    with_deps = skilldev._remote_paths("cccccccccccc", dep_count=2)
    assert set(with_deps) == {"runtime", "dep0", "dep1", "source", "tests"}
    assert len(set(with_deps.values())) == 5


def test_bundled_example_il_files_are_static_clean():
    files = sorted((SKILL_DIR / "examples").rglob("*.il"))
    assert len(files) >= 4
    for path in files:
        report = skilldev.scan_file(path)
        assert report["errors"] == [], (path, report["errors"])
        assert report["warnings"] == [], (path, report["warnings"])
        for defn in report["definitions"]:
            assert not defn["name"].startswith("vsdev"), (path, defn)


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
        "references/bridge-skill-api.md",
        "references/testing-patterns.md",
        "references/language-notes.md",
        "references/runner-reference.md",
        "references/api-packaging.md",
        "references/live-verification.md",
        "examples/bridge-compose/build_and_test.py",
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


# ---------------------------------------------------------------------------
# Mocked VirtuosoClient tests for run_live_test()
# ---------------------------------------------------------------------------


def _ok(output: str = "t"):
    return SimpleNamespace(ok=True, output=output, errors=[], metadata={}, status="ok")


def _err(errors, *, metadata=None):
    return SimpleNamespace(
        ok=False, output="", errors=list(errors), metadata=metadata or {}, status="error"
    )


class _FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.uploads = []
        self.skill_calls = []
        self.shell_calls = []

    def upload_file(self, local_path, remote_path, timeout=30.0):
        self.uploads.append((local_path, remote_path, timeout))
        return _ok()

    def execute_skill(self, expr, timeout=30.0, retry_connect=True):
        self.skill_calls.append((expr, timeout, retry_connect))
        return self.responses.pop(0)

    def run_shell_command(self, command, timeout=30.0):
        self.shell_calls.append((command, timeout))
        return _ok()


def _make_test_args(tmp_path, *, loads=(), keep_remote=False):
    src = tmp_path / "src.il"
    tst = tmp_path / "src_tests.il"
    src.write_text("procedure(myDemoAdd(a b) a + b)\n", encoding="utf-8")
    tst.write_text('vsdevTest("ok" lambda(() vsdevEqual(myDemoAdd(1 2) 3)))\n', encoding="utf-8")
    dep_paths = []
    for idx, content in enumerate(loads):
        dep = tmp_path / ("dep%d.il" % idx)
        dep.write_text(content, encoding="utf-8")
        dep_paths.append(dep)
    return argparse.Namespace(
        source=src,
        tests=tst,
        load=dep_paths,
        env=None,
        timeout=30.0,
        json=True,
        keep_remote=keep_remote,
        no_scan=False,
    )


def _run_with_fake_client(args, fake):
    orig = skilldev._client_from_args
    skilldev._client_from_args = lambda _args: fake
    try:
        return skilldev.run_live_test(args)
    finally:
        skilldev._client_from_args = orig


def test_run_live_test_pass_flow_uses_no_retry_and_cleans_up(tmp_path):
    args = _make_test_args(tmp_path)
    fake = _FakeClient(
        [_ok(), _ok(), _ok(), _ok(), _ok('(("PASS" "ok" ""))')]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_OK
    assert report["status"] == "passed"
    assert report["summary"] == {"total": 1, "passed": 1, "failed": 0}
    assert report["cleanup"] == "removed"
    assert report["uncertain"] is False
    assert len(fake.uploads) == 3
    assert all(retry is False for _, _, retry in fake.skill_calls)
    assert len(fake.shell_calls) == 1
    assert fake.shell_calls[0][0].startswith("rm -f ")


def test_run_live_test_loads_dependencies_before_source(tmp_path):
    args = _make_test_args(tmp_path, loads=["procedure(myHelper() 1)\n"])
    fake = _FakeClient(
        [_ok(), _ok(), _ok(), _ok(), _ok(), _ok('(("PASS" "ok" ""))')]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_OK
    assert len(report["loads"]) == 1
    assert len(fake.uploads) == 4
    remote_order = [remote for _, remote, _ in fake.uploads]
    assert remote_order[0].endswith("_runtime.il")
    assert remote_order[1].endswith("_dep0.il")
    assert remote_order[2].endswith("_source.il")
    assert remote_order[3].endswith("_tests.il")
    assert "_dep0.il" in fake.skill_calls[2][0]
    assert "_source.il" in fake.skill_calls[3][0]
    assert "_tests.il" in fake.skill_calls[4][0]
    assert "_dep0.il" in fake.shell_calls[0][0]


def test_run_live_test_failure_returns_exit_1_and_cleans_up(tmp_path):
    args = _make_test_args(tmp_path)
    fake = _FakeClient(
        [_ok(), _ok(), _ok(), _ok(), _ok('(("FAIL" "bad" "expected 2, got 1"))')]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_FAILED
    assert report["status"] == "failed"
    assert report["summary"] == {"total": 1, "passed": 0, "failed": 1}
    assert report["cleanup"] == "removed"
    assert len(fake.shell_calls) == 1


def test_run_live_test_load_error_returns_exit_2_with_phase(tmp_path):
    args = _make_test_args(tmp_path)
    fake = _FakeClient(
        [_ok(), _ok(), _err(["*Error* syntax error at line 1"])]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_ERROR
    assert report["status"] == "error"
    assert report["phase"] == "load source"
    assert report["uncertain"] is False
    assert report["cleanup"] == "removed"
    assert len(fake.shell_calls) == 1


def test_run_live_test_timeout_marks_uncertain_and_skips_cleanup(tmp_path):
    args = _make_test_args(tmp_path)
    fake = _FakeClient(
        [_ok(), _ok(), _ok(), _ok(), _err(["Request timed out after 30s"])]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_ERROR
    assert report["status"] == "error"
    assert report["phase"] == "run tests"
    assert report["uncertain"] is True
    assert report["cleanup"].startswith("skipped")
    assert len(report["remote_files"]) == 3
    assert fake.shell_calls == []


def test_bridge_compose_example_generates_static_clean_il(tmp_path):
    mod = _load_module(
        "vb_test_bridge_compose",
        SKILL_DIR / "examples" / "bridge-compose" / "build_and_test.py",
    )
    source, tests = mod.generate(tmp_path)
    for path in (source, tests):
        report = skilldev.scan_file(path)
        assert report["errors"] == [], (path, report["errors"])
        assert report["warnings"] == [], (path, report["warnings"])
    assert "dbOpenCellViewByType" in source.read_text(encoding="utf-8")
    assert "unwindProtect" in source.read_text(encoding="utf-8")


def test_client_from_args_forwards_profile_and_guard():
    import virtuoso_bridge

    called = {}

    class _StubDialogs:
        def enable_guard(self):
            called["guard"] = True

    class _StubClient:
        dialogs = _StubDialogs()

    orig = virtuoso_bridge.VirtuosoClient

    class _FakeFactory:
        @classmethod
        def from_env(cls, *, timeout=30, profile=None, log_to_ciw=True):
            called["timeout"] = timeout
            called["profile"] = profile
            called["log_to_ciw"] = log_to_ciw
            return _StubClient()

    virtuoso_bridge.VirtuosoClient = _FakeFactory
    try:
        args = argparse.Namespace(
            env=None, timeout=45.0, profile="lab1", guard=True
        )
        client = skilldev._client_from_args(args)
    finally:
        virtuoso_bridge.VirtuosoClient = orig

    assert isinstance(client, _StubClient)
    assert called == {
        "timeout": 45.0,
        "profile": "lab1",
        "log_to_ciw": False,
        "guard": True,
    }


def test_run_live_test_keep_remote_skips_cleanup(tmp_path):
    args = _make_test_args(tmp_path, keep_remote=True)
    fake = _FakeClient(
        [_ok(), _ok(), _ok(), _ok(), _ok('(("PASS" "ok" ""))')]
    )
    code, report = _run_with_fake_client(args, fake)
    assert code == skilldev.EXIT_OK
    assert report["cleanup"] == "kept (--keep-remote)"
    assert fake.shell_calls == []
