---
name: virtuoso-skill-dev
description: "Author and live-validate Cadence Virtuoso SKILL (.il) via virtuoso-bridge-lite: run offline delimiter/risk checks, load source and test files into a live CIW, and execute a structured per-test harness. Use when writing or debugging SKILL procedures, verifying real Virtuoso API behavior, building SKILL regression tests, or reviewing a .il file before loading it."
---

# Virtuoso SKILL development and live verification

Tight feedback loop for authoring and testing `.il` code: **reuse
`virtuoso-bridge-lite`'s SKILL API library first**, verify any uncovered
Cadence APIs against the installed docs, write custom source and tests
separately, run the offline check, load and run them in Virtuoso, and act on
structured PASS/FAIL evidence.

Connection setup, shared-CIW/dialog rules, and Cadence API doc lookup belong to
the companion `virtuoso` skill (`virtuoso-bridge status`, `doc-info`,
`skill-find`, `skill-info`, `doc-search`). If that skill is not installed, see
the [virtuoso-bridge-lite guide](https://virtuoso-bridge.tokenzhang.com/guide/).

## Reuse `virtuoso-bridge-lite` SKILL API as the primary library

- **Prefer existing bridge SKILL builders over raw SKILL strings.** Reuse
  `virtuoso_bridge.virtuoso.ops` (`q`, `open_cell_view`, `require_view_skill`,
  `close_current_cellview`, `skill_point`), `virtuoso_bridge.virtuoso.basic.composition`
  (`compose_skill_script`, `protected_skill`), `virtuoso_bridge.virtuoso.skill_output`
  (`parse_sexpr`, `decode_skill_output`), and the domain modules
  (`schematic`, `layout`, `symbol`, `library`, `maestro`) as your SKILL library.
- **Write custom `.il` code only for the uncovered delta** — Cadence APIs not
  wrapped by `virtuoso-bridge-lite`, tight in-CIW loops, or standalone `.il`
  deliverables loaded without Python. See [bridge-skill-api.md](references/bridge-skill-api.md).

## Scope and safety

- **Live SKILL is not sandboxed.** Read every `.il` file before loading it. Use
  a scratch or dedicated CIW for exploratory or mutating tests.
- **One global function namespace.** Loading a `.il` file can overwrite existing
  functions. Give new functions a unique project prefix; never use `vsdev*`
  (reserved by this harness).
- **No GUI forms or long waits in unattended tests.** Popups block the single
  CIW lane and cause timeouts.
- **A timeout is an unknown outcome, not a failure.** Never retry, dismiss
  dialogs, purge sessions, or restart the daemon after a lost reply. The runner
  uses `retry_connect=False` and skips cleanup on uncertain outcomes; inspect
  the CIW and reconcile first.
- **Layer honesty.** `check` is a lexer-level gate, not a compiler; a green
  functional test proves only the assertions executed in that Virtuoso release,
  not electrical sign-off.
- **Keep secrets and foundry data out of public examples.** Use pure SKILL or
  `analogLib` for portable suites.

## Workflow

Set `SKILL_DIR` to this skill's real directory and use a Python interpreter
with `virtuoso_bridge` installed.

### 1. Confirm the target and verify APIs

```sh
virtuoso-bridge status
virtuoso-bridge doc-info          # identify release/doc layout once per host
virtuoso-bridge skill-find schCheck
virtuoso-bridge skill-info schCheck
```

Use the target host's installed docs (`skill-find` / `skill-info` / `doc-search`
or CIW `Tools → Finder`) instead of guessing SKILL function signatures from
memory. Language syntax keywords (`procedure`, `let`, `when`, `@optional`) are
verified in the SKILL Language reference or a minimal live probe.

### 2. Separate source and tests

Keep reusable procedures in `source.il` with no top-level side effects; put
test registrations in `source_tests.il`:

```skill
vsdevTest("add two integers"
  lambda(() vsdevEqual(myPrefixAdd(2 3) 5)))

vsdevTest("rejects nil"
  lambda(() vsdevError(lambda(() myPrefixAdd(nil 1)))))
```

A test **passes when it returns normally** (including `nil`). Fail explicitly
with `vsdevEqual`, `vsdevTrue`, `vsdevFail`, or `error(...)`.

### 3. Check offline first

```sh
python "$SKILL_DIR/scripts/skilldev.py" check source.il source_tests.il
```

Catches unbalanced parentheses, unterminated strings/comments, and duplicate
`procedure`/`defun` definitions, and warns on risky calls (`exit`, GUI forms,
deletes, shell execution, simulations). Do not skip this: IC 6.1.7 `load()` can
silently accept some missing closing parentheses.

### 4. Run live in Virtuoso

```sh
python "$SKILL_DIR/scripts/skilldev.py" test source.il source_tests.il --json
# Multi-file modules / named bridge profile / shared-CIW dialog guard:
python "$SKILL_DIR/scripts/skilldev.py" test source.il source_tests.il \
  --load helper.il --profile myprof --guard --json
```

The runner re-runs `check` (unless `--no-scan`), uploads runtime, any `--load`
dependencies, source, and tests to unique ASCII `/tmp/vsd_<id>_*.il` paths,
resets `vsdevTests`, loads them in order, calls `vsdevRun()`, and removes its
own temp files (unless `--keep-remote` or uncertain).

- `--timeout` applies **per bridge request** (all tests run in one `vsdevRun()`).
- Exit codes: `0` all passed; `1` check/test failure; `2` setup, load,
  static-before-live, connection, or protocol error (no test verdict).

### 5. Triage evidence

- **Static error** → fix the reported line before sending anything live.
- **Load error (exit 2)** → inspect the `CDS.log` `*Error*` line; note earlier
  forms in the file may already be defined in the global namespace.
- **FAIL (exit 1)** → inspect the assertion message; fix one thing and rerun.
- **Timeout / `uncertain: true`** → stop immediately; inspect the CIW and
  reconcile before sending any further requests.

## Harness API (`scripts/skilldev_runtime.il`)

| Function | Purpose |
| --- | --- |
| `vsdevReset()` | Clear all registered tests. |
| `vsdevTest(name fn)` | Register a zero-argument test thunk/symbol. |
| `vsdevRun()` | Run tests in registration order; return `("PASS"\|"FAIL" name message)` list. |
| `vsdevEqual(actual expected)` | Raise unless `equal(actual expected)`. |
| `vsdevNear(actual expected tol)` | Raise unless numeric `\|actual - expected\| <= tol`. |
| `vsdevTrue(value)` | Raise when `value` is `nil` (`0` and `""` are truthy in SKILL). |
| `vsdevFail(message)` | Unconditional failure with `message`. |
| `vsdevError(fn)` | Pass only if calling zero-arg `fn` raises a SKILL error (a normal `nil` return fails). |
| `vsdevErrorMatch(fn pattern)` | Pass only if `fn` raises a SKILL error matching regex `pattern`. |

## Packaging reusable SKILL helpers

When delivering a reusable `.il` library rather than a one-off probe: loading
must only define procedures (no top-level side effects), expose inputs as
explicit formals with `@optional (name default)`, validate before mutation,
run `schCheck`/`dbCheck` before `dbSave`, close handles via `unwindProtect`
without losing `errset.errset`, and return a structured alist report. See
[api-packaging.md](references/api-packaging.md).

## References

| Need | Read |
| --- | --- |
| Reuse `virtuoso-bridge-lite` SKILL API builders & ops as a library | [bridge-skill-api.md](references/bridge-skill-api.md) |
| Test templates, float assertions, read-only & cleanup patterns | [testing-patterns.md](references/testing-patterns.md) |
| SKILL gotchas verified on IC 6.1.7 (`unwindProtect`, closures, `prog`, etc.) | [language-notes.md](references/language-notes.md) |
| CLI flags, JSON schema, exit codes, remote cleanup | [runner-reference.md](references/runner-reference.md) |
| Reusable SKILL API template and delivery checklist | [api-packaging.md](references/api-packaging.md) |
| Live verification evidence on Virtuoso 6.1.7-64b | [live-verification.md](references/live-verification.md) |
| Connection, shared CIW/dialogs, `skill-find`/`skill-info`/`doc-search` | companion `virtuoso` skill |
