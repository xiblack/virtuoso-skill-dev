# Virtuoso SKILL Forge

An open-source agent skill for **writing and live-validating Cadence Virtuoso
SKILL** through [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite).

Repository: <https://github.com/xiblack/virtuoso-skill-dev> (MIT).

The skill gives an AI coding agent a repeatable loop:

```text
verify the installed API → write source → write tests → static check
→ load into the live CIW → structured PASS/FAIL evidence → fix → rerun
```

It is more than a prompt. The package contains a small in-Virtuoso test harness
and a standalone Python runner that uses the bridge connection you already
have. No MCP server, SaaS service, or extra Python dependency is required.

## Universal SKILL operation workflow (any SKILL)

This section is the general contract for any SKILL delivered through this
skill: one-off expressions, reusable libraries, schematic/layout automation,
or a domain-specific package such as a wire-label renamer. A domain SOP (for
example a net-label runbook) is an **instance** of this contract and must not
weaken it. Read this before writing or loading a deliverable, not only before
shipping the bundled examples. The agent-facing checklist is in
[`references/universal-sop.md`](references/universal-sop.md).

### A. Universal constraints

1. **Scope and authority come first.** State the exactly authorized
   libraries/cells/views, operation, whether the change is read-only or
   mutating, and acceptance criteria. Do not act beyond the stated target just
   because the bridge can reach it. If scope is missing for a mutation, ask or
   remain read-only.
2. **Confirm the actual target and version.** Check the live connection and
   record the Virtuoso release, bridge/profile, and library/cell/view. Confirm
   that the selected CIW belongs to the intended process. For every API call,
   **prefer the local SKILL API Finder snapshot** in `api-finder/` through
   `scripts/api_lookup.py` when it matches the target release (the workspace
   IC 6.1.7 snapshot is local-only). If it is missing, the release differs, or
   the name is absent, query the target CIW's SKILL API Finder (IC 6.1.7:
   `Tools → Finder`; `cdsFinder`). Copy its exact spelling and syntax, then
   confirm with the installed docs or a live test. Read
   [api-finder-first.md](references/api-finder-first.md) for lookup workflow
   and the function-versus-keyword rule. Installed docs and the actual release
   override memory of a signature.
3. **Read-only first, then write.** Inventory names, types, counts, owners and
   current state with non-mutating queries. Build the input map and check
   collisions/omissions against that inventory before any edit. Never assume
   from names or from an old example.
4. **Mutate only owned objects.** Prefer a scratch/private CIW for exploratory
   or state-changing work. Record a backup/restore route for important data.
   Refuse broad delete/reset/cleanup calls; remove only objects you created.
5. **Do not let `load` have hidden actions.** A reusable library file defines
   procedures; loading it must not rename, save, delete, launch, or run a
   simulation. A one-off script may perform work only when explicitly invoked
   and clearly labeled as such.
6. **No hidden inputs.** Every configurable input is a formal parameter. Use
   `@optional (name default)` for trailing defaults and show them in the
   signature and docs. Do not read operational state from undeclared globals.
   Give dangerous options a safe default; never make implicit merge/delete the
   silent behavior.
7. **Validate before mutation.** Check non-empty strings, list shape, duplicate
   keys, conflicting targets, and boolean switches before opening/editing.
   Reject ambiguous cases instead of guessing. Return a structured report
   (changed/missing/check counts/etc.), not just `t`/`nil`.
8. **Read before write; check before save.** For a database mutation, update
   in memory, run the applicable domain check (`schCheck`, `dbCheck`, or the
   documented equivalent), and save only when the check has no errors. State
   explicitly whether the function saves; if a check/save fails, leave the old
   persisted state intact and report the failure.
9. **Always close what you opened, without losing errors.** Close cellviews on
   all success and error paths. If close/reset operations can wipe
   `errset.errset`, capture the original error object before closing and
   re-raise its message afterwards. Test the error text, not only that an
   error occurred. Do not hide partial failure behind `t`/`nil`.
10. **Verify after writing.** Read the object back and compare with pre-write
    inventory: names/counts, connectivity, parameters and check status. A
    `dbSave` return value is not by itself proof of the intended result.
    Keep the expected/actual values in the report/evidence.
11. **Plan the rollback.** For a mutation, document the inverse operation or
    the restore point before starting. If no exact inverse exists, say so.
    Never claim "safe" without a recovery path; do not cover a failed rollback
    with a success report.
12. **Uncertainty is not failure and never a retry trigger.** A timeout or a
    lost reply may mean the operation executed. Do not resend, dismiss a
    dialog, purge a session, restart a daemon, or change target to "unstick"
    it. Stop, inspect out of band, reconcile, then decide with the user.
13. **Respect the one global namespace.** Choose a distinctive project prefix
    for public and helper procedures; do not use `vsdev*` (reserved by this
    harness) or common names. Mention collisions and reload behavior. A
    reusable file must be safe to load into the intended CIW.
14. **Prove behavior at the right layer.** Offline delimiters/static checks,
    live functional tests on real Virtuoso, and electrical/PDK checks are three
    different layers. Report each separately; a green test proves only its
    assertions on that installation. Do not call a syntax/functional test an
    electrical sign-off.
15. **Evidence and handoff are part of delivery.** Record target/version,
    commands or run IDs, inputs/defaults, before/after values, check counts,
    failures and recovery. Keep secrets, tokens and proprietary PDK data out
    of public docs/evidence. Every deliverable includes:
    - a source header (purpose, load command, public signatures/defaults,
      parameter rules, return fields, side-effect/safety rules, and a commented
      minimal example);
    - a README parameter/default table and a commented call example;
    - a restore/undo note and the offline/live test commands and results.

### B. Authoring/review workflow (developer or agent)

1. **Define scope and acceptance.** Write the target objects, allowed
   mutations, non-goals and pass/fail conditions first. Decide whether the
   result is a test, a reusable library, or both.
2. **Confirm environment.** Check `virtuoso-bridge status`; confirm the docked
   Virtuoso release and docs availability. Never silently reconfigure a shared
   host or start/stop its daemon.
3. **Verify APIs from the local API Finder snapshot first.** Use
   `scripts/api_lookup.py` against `api-finder/` when the target release
   matches; otherwise use the target CIW's SKILL API Finder. Copy the exact
   name, argument order and returns. Use installed documentation or a minimal
   live probe when the Finder is unavailable; syntax keywords (`procedure`,
   `let`, `when`, `@optional`) are checked in the SKILL Language
   reference/live compile, not only the function index. Note what was actually
   verified; absence from examples is not evidence that an API does not exist.
   Automation can use `skill-find` / `skill-info` / `doc-search` when the
   installed docs resolve. The detailed workflow and a name audit of the
   bundled examples are in
   [api-finder-first.md](references/api-finder-first.md).
4. **Design the API before the implementation.** Pick public entrypoints,
   required formals, defaults, validation, report fields, save/close behavior,
   and the undo path. Keep helpers behind a prefix; loading must be passive.
5. **Write source and tests separately.** Tests register named cases and assert
   observable behavior. Include default and overridden parameters, invalid
   inputs, no-op/partial cases, a check/save failure path and a round-trip.
6. **Run the offline layer first.** `skilldev.py check` is a lexer-level gate,
   not a compiler; fix reported delimiter/string/duplicate issues before any
   live call. Record that a clean static result is not proof of behavior.
7. **Run live tests on a scratch-owned fixture.** Start with read-only assertions;
   only then run mutation tests. Keep timeouts per request, not per test.
   Confirm the fixture is restored after round trips and that no scratch
   library/cell/temp file remains.
8. **Review against this contract and the domain SOP.** Check every universal
   constraint (above), error-message preservation, cleanup, and remaining
   limitations. When a domain adds a stronger check (for example net/pin
   collision detection), it belongs in that domain SOP and must be tested.
9. **Document and package.** Update the source header, README parameter table,
   usage example, undo steps and evidence before handoff. Re-run checks after
   any signature/doc change; rebuild and checksum the release archive.

### C. Operating workflow (using an existing SKILL on a live design)

1. **Authorize and isolate.** Confirm target lib/cell/view and mutation scope;
   use a private/scratch CIW and a backup/restore point for important data.
2. **Load and identify.** Load the `.il` in the intended CIW; confirm the
   callable entrypoints exist and note the file/version/hash. Loading must not
   execute work.
3. **Read-only inventory.** Query the actual object state (names, counts,
   types, connectivity, pins/ports as applicable). Save the before-state for
   comparison. Do not assume it matches the README example.
4. **Choose formals and defaults.** Build the exact input map/list. Defaults
   are part of the contract; override only with a documented value. Confirm
   conflicts/omissions against the inventory; use strict mode unless partial
   intent is explicit and recorded.
5. **Execute the smallest authorized change.** Prefer the file-level wrapper
   only when its open/check/save/close semantics are what you want. If the
   cellview is already open for editing, use the core function with that `cv`
   and save explicitly. Never paper over an error with a retry.
6. **Verify the saved result.** Compare readback with the before inventory and
   expected values; check all reported fields. Confirm whether the function
   saved, and that unrelated objects/pins were left as documented.
7. **Roll back on bad result.** Apply the documented inverse or restore the
   previous view/commit. Re-verify after rollback. If the operation was
   uncertain or rollback cannot be proven, stop and ask for a human decision.
8. **Record and clean up.** Keep the input, report, before/after evidence and
   version. Remove only owned temporary objects/files. State any residual risk
   or untested layer plainly.

### D. Stop conditions

Stop before sending a mutating request if: authorization/target is unclear;
the live connection, release or docs mismatch the assumption; a dialog is
present; the timeout budget cannot cover the operation; or a conflict cannot
be resolved by an explicit documented rule. After a timeout/lost reply, stop
until the original outcome is reconciled.

Use the detailed domain SOP for the operation-specific objects and checks
(for example net-label collision rules and `schCheck` refresh). The universal
constraints remain in force in every domain.

## What is here

| Path | Purpose |
| --- | --- |
| [`SKILL.md`](SKILL.md) | Agent entrypoint: workflow, safety rules, when to read each reference. |
| [`scripts/skilldev.py`](scripts/skilldev.py) | Offline checker and live test runner (CLI). |
| [`scripts/api_lookup.py`](scripts/api_lookup.py) | Search the local SKILL API Finder snapshot (`api-finder/`) or any `--finder-dir` `.fnd` tree. |
| [`scripts/skill_help.py`](scripts/skill_help.py) | Offline query of this skill's CLI commands, harness functions, helper scripts and Markdown usage docs. |
| [`scripts/skilldev_runtime.il`](scripts/skilldev_runtime.il) | Tiny classic-SKILL harness loaded inside Virtuoso. |
| [`references/`](references/) | Language notes, test patterns, runner protocol, live evidence. |
| [`examples/clamp`](examples/clamp) | Pure-SKILL example with six passing live tests. |
| [`examples/db-read`](examples/db-read) | Read-only database example with cleanup on success/error. |

## Requirements

- Cadence Virtuoso reachable through a configured
  [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
  connection for live tests. Offline `check` needs no Virtuoso.
- Python 3.9 or newer for the runner.
- The `virtuoso-bridge` Python package in the interpreter running the script
  (install from a virtuoso-bridge-lite checkout with `uv pip install -e .`,
  or use the project virtualenv).

The included workflow is tested against Virtuoso **6.1.7-64b**; see
[live-verification.md](references/live-verification.md). It uses only a small
classic-SKILL surface so it can also be tried on newer releases, but the live
layer must be re-run on the release you actually use.

## Agent compatibility and install

This package follows the open **Agent Skills** directory convention: one skill
directory with [`SKILL.md`](SKILL.md) at its root (`name` and `description`
frontmatter), relative resource paths, and no host-specific hooks, MCP
registration, UI tool, or chat-product API. The agent needs to read files,
run a shell command, and have Python 3.9+ with `virtuoso_bridge` installed plus
a configured bridge connection. Any agent can also be pointed directly at
`SKILL.md` and this directory if it has no skill loader. Hosts that implement
Agent Skills discover it from the description like any other skill.

Tested host: **DeepSeek Harness (DSH)**. Other Agent Skills-compatible hosts
(for example Claude Code, Codex, Cursor, Gemini CLI) use the same folder
contents and their own documented skills directory; they were not individually
tested here. The Python runner and SKILL harness are OS/host-neutral.

Copy the whole directory (keep `scripts/`, `references/`, `examples/` beside
`SKILL.md`) into the host's skill directory. Use a folder named
`virtuoso-skill-dev`. Examples, to be checked against the host's docs:

| Host | Example skill directory | Folder inside it |
| --- | --- | --- |
| DeepSeek Harness | `.dsh/skills/` in the workspace | `virtuoso-skill-dev/` |
| Claude Code | `.claude/skills/` or `~/.claude/skills/` | `virtuoso-skill-dev/` |
| Other Agent Skills host | the directory documented by that host | `virtuoso-skill-dev/` |

From a clone where this directory is `skills/virtuoso-skill-dev`:

```sh
# Generic copy: replace <skills-dir> with your host's documented directory.
mkdir -p "<skills-dir>"
cp -R skills/virtuoso-skill-dev "<skills-dir>/virtuoso-skill-dev"
```

If you clone this package as a standalone repository, the repository root is
already the skill directory; clone or copy it under a folder named
`virtuoso-skill-dev` in `<skills-dir>`. Reload the host's skill list if a new
skill is not detected immediately.

```sh
git clone https://github.com/xiblack/virtuoso-skill-dev.git \
  "<skills-dir>/virtuoso-skill-dev"
```

From this standalone repository you can copy the skill with the portable
installer instead of doing it by hand:

```sh
sh scripts/install-for-agent.sh "<skills-dir>"
# example: sh scripts/install-for-agent.sh "$HOME/.claude/skills"
```

The installer refuses to overwrite an existing destination and copies
`SKILL.md`, `README.md`, `LICENSE`, `scripts/`, `references/`, `examples/` and
`tests/`; it also copies a local `api-finder/` snapshot when present (that
snapshot is not part of the public repo). It does not depend on Node, MCP, or
a specific agent.

Set `SKILL_DIR` to the installed directory in the commands below:

```sh
export SKILL_DIR="/absolute/path/to/skills/virtuoso-skill-dev"
export PYTHON="python3"   # or .venv/bin/python where that is the configured interpreter
```

The runner is intentionally not pinned to a particular virtualenv. Run it with
the interpreter that can `import virtuoso_bridge`.

## Query this skill's functions and usage

Before guessing what a command or harness function does, ask the skill itself:

```sh
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py"              # overview
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" --list       # public names by kind
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" vsdevTest    # signature, purpose, example, docs
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" check --json # machine-readable summary
"$PYTHON" "$SKILL_DIR/scripts/skill_help.py" --search timeout
```

`skill_help.py` is offline and searches `SKILL.md`, `README.md` and
`references/*.md`; known names also return their signature, a short purpose,
examples, caveats and the document to read. For **Cadence SKILL API** names and
syntax (for example `schCheck` or `dbOpenCellViewByType`), use
`scripts/api_lookup.py` with the local `api-finder/` snapshot instead:

```sh
"$PYTHON" "$SKILL_DIR/scripts/api_lookup.py" schCheck
```

## Quick start

The bundled examples need no PDK data and do not modify a library:

```sh
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  check "$SKILL_DIR/examples/clamp/clamp.il" \
        "$SKILL_DIR/examples/clamp/clamp_tests.il"

# Use whichever Python sees virtuoso_bridge:
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" \
  test "$SKILL_DIR/examples/clamp/clamp.il" \
       "$SKILL_DIR/examples/clamp/clamp_tests.il" --json
```

Expected live result: `status: "passed"`, six tests, exit code `0`. A `check`
pass is only a static result; the live run is the part that proves the SKILL
executed in Virtuoso.

Typical human output:

```text
Virtuoso SKILL Forge 0.1.0  run 5822e8f3d918
  source: examples/clamp/clamp.il
  tests : examples/clamp/clamp_tests.il
  PASS  clamp keeps an in-range value
  PASS  clamp raises a low value
  ...
  Result: PASS (6 passed, 0 failed, 6 total)
```

For your own code, use the `myTeam*` / `myPrefix*` prefixes in the test
templates. Keep source and tests separate:

```skill
;; source.il
procedure(myTeamAdd(a b) a + b)

;; source_tests.il
vsdevTest("add two integers"
  lambda(() vsdevEqual(myTeamAdd(2 3) 5)))

vsdevTest("rejects nil"
  lambda(() vsdevError(lambda(() myTeamAdd(nil 1)))))
```

```sh
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" check source.il source_tests.il
"$PYTHON" "$SKILL_DIR/scripts/skilldev.py" test  source.il source_tests.il
```

`vsdevTest` registers a zero-argument thunk. A normal return (including `nil`)
is a pass; use `vsdevEqual`, `vsdevTrue`, `vsdevFail`, or `error(...)` to make
the thunk fail. `vsdevRun()` catches SKILL errors around each test and returns
a structured record per test. It cannot interrupt hangs, sleeps, `exit()`, or a
modal form — see the safety notes below.

## What the runner verifies

For each `test` invocation the runner:

1. checks delimiters, unterminated strings/comments, duplicate top-level
   `procedure` definitions, and risky calls **without touching the bridge**;
2. uploads the runtime, source, and tests to unique ASCII
   `/tmp/vsd_<id>_*.il` paths using the bridge;
3. loads the runtime, calls `vsdevReset()`, loads source, loads tests;
4. calls `vsdevRun()` and turns the returned SKILL list into a report;
5. removes its own remote files, unless `--keep-remote` was set or the outcome
   is uncertain.

The load wrapper reports the real `*Error*` message from `CDS.log` along with
`load`'s line number. The live load/reset/run calls pass
`retry_connect=False`, so a lost reply is not silently replayed. A timeout is
reported as an **uncertain outcome**: no cleanup and no retry. Inspect the CIW
and reconcile the request first.

`--timeout` limits each bridge request, not each test. All tests in one file
run in a single request. This is deliberate, simple, and fast, but a slow test
can consume the whole budget.

## Safety model

- **Not a sandbox.** SKILL executes with the license and filesystem permissions
  of the selected live CIW. Read the code before loading it, especially
  third-party or model-generated snippets.
- **Shared CIW is user-owned.** Prefer a scratch/dedicated CIW for exploratory
  or mutation tests. Do not let a test replace an existing design, run a
  simulation, save a design, or dismiss a dialog unless that live effect is
  explicitly authorized.
- **No GUI forms / long sleeps in unattended tests.** They block the one CIW
  request lane and turn later calls into timeouts.
- **No broad cleanup.** Tests own only objects they create. Use unique names
  and `unwindProtect` cleanup expressions; this harness adds no rollback
  transaction. The runner only removes its own random `/tmp/vsd_*` files.
- **One global function namespace.** Loading a file can redefine a function
  that was already loaded. Use a distinct prefix; avoid the harness's `vsdev*`
  names. A scratch CIW remains the strongest isolation.
- **No secrets or foundry data in examples.** Keep tokens, `.env` values, PDK
  data, and proprietary cell names out of public repositories and logs.

## Results and exit codes

| Exit | Meaning |
| --- | --- |
| `0` | static check clean, or all registered tests passed |
| `1` | at least one test failed, or `check` found errors / strict warnings |
| `2` | setup, upload, static-check, load, connection, parse, or protocol error — no test verdict |

`--json` prints one machine-readable object on stdout. A passed live report
includes `summary: {total, passed, failed}`, one `results` entry per test, a
`run_id`, the remote paths it used, and a `cleanup` field. See
[runner-reference.md](references/runner-reference.md) for the full protocol and
failure classification.

The runner is a **test harness**, not an electrical acceptance tool. It does
not replace Spectre simulation, schematic/layout connectivity checks, or the
`virtuoso` skill's device/CDF callbacks. A green test establishes only the
assertions that executed on that installation.

## Extending and contributing

- Keep source and tests separate; tests should assert behavior, not merely
  "did not throw".
- Add tests for new static-check behavior to `tests/test_skill_dev.py` at the
  repository root; these are offline and need no Cadence license.
- If you change the harness or runner protocol, update `SKILL.md`,
  `references/runner-reference.md`, and the live-verification notes.
- Before claiming a new Cadence release is supported, run both examples and
  record the Virtuoso version, commands, and results in a new dated section of
  [live-verification.md](references/live-verification.md).
- Do not commit tokens, `.env` files, lab paths, foundry PDK data, or captured
  proprietary design content. Use synthetic or standard `analogLib` examples.

## Acknowledgements

This skill is built on the open-source
[virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
project, which provides the bridge, CLI, Python/SKILL execution layer, skills,
examples, and documentation that make it possible to work with Virtuoso from
an agent. Many thanks to its maintainers and contributors — in particular
Zhishuai Zhang, Xintian Li, Nan Sun, and Lu Jie — for making the project
available under the MIT License.

This is an independent companion skill and is not an official
virtuoso-bridge-lite product. Any bugs or limitations in this package are ours,
not theirs.

## License

MIT, the same license as virtuoso-bridge-lite. See [LICENSE](LICENSE).
