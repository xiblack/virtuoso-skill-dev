# Changelog

## 0.5.0 - 2026-12-24

- Adopt `virtuoso-bridge-lite`'s SKILL API library as the primary building
  block across both the runner and authoring workflow.
- Refactor `scripts/skilldev.py` to reuse `virtuoso-bridge-lite` APIs directly:
  `virtuoso_bridge.virtuoso.skill_output.parse_sexpr` (removing the duplicate
  custom S-expr fallback), `virtuoso_bridge.virtuoso.ops.q`,
  `VirtuosoClient.from_env(profile=...)` (`--profile`), and
  `client.dialogs.enable_guard()` (`--guard`).
- Add `references/bridge-skill-api.md` cataloging `virtuoso-bridge-lite`'s
  SKILL builder/ops libraries (`ops`, `basic.composition`, `schematic`,
  `layout`, `symbol`, `library`, `maestro`) and composition patterns.
- Add runnable example `examples/bridge-compose/build_and_test.py` showing how
  to generate and statically check `.il` procedures composed directly from
  `virtuoso-bridge-lite` SKILL API builders.
- Expand offline test suite to cover `--profile`, `--guard`, `q()` load
  fallback, and the `bridge-compose` example.

## 0.4.1 - 2026-12-24

- Fix `vsdevError(fn)` in `scripts/skilldev_runtime.il`: check `errset(...)`
  directly instead of `car(errset(...))` so a call that returns `nil` without
  raising an error properly fails; suppress expected error chatter in CIW via
  `errset(... nil)`.
- Validate that `fn` passed to `vsdevTest(name fn)` is a callable function
  object or defined function symbol at registration time.
- Add `vsdevNear(actual expected tolerance)` and `vsdevErrorMatch(fn pattern)`
  assertion helpers to `scripts/skilldev_runtime.il`.
- Match both C-style and Lisp-style calls (`(exit 1)`, `(system ...)`, etc.)
  in `RISKY_CALLS` static scan warnings.
- Add repeatable `--load FILE` option to `scripts/skilldev.py test` for
  multi-file SKILL dependencies, shell-quote cleanup paths, and add a
  pure-Python S-expression parser fallback.
- Rename bundled example functions from `vsdevExample*` to `demo*` so examples
  do not use the harness's reserved `vsdev*` prefix.
- Expand offline unit tests (25) with mocked `VirtuosoClient` coverage of
  `run_live_test()` (pass, fail, `--load`, load error, `--keep-remote`, and
  timeout `uncertain=True` no-cleanup behavior).

## 0.4.0 - 2026-12-24

- Streamline the skill around its core value: offline `.il` checks
  (`scripts/skilldev.py check`) and live per-test SKILL execution
  (`scripts/skilldev.py test` + `scripts/skilldev_runtime.il`).
- Remove redundant API Finder snapshot tooling (`scripts/api_finder_store.py`,
  `scripts/api_lookup.py`, `references/api-finder-first.md`) in favor of
  `virtuoso-bridge-lite`'s native `doc-info`, `skill-find`, `skill-info`, and
  `doc-search` commands.
- Remove `scripts/skill_help.py` (redundant hardcoded mirror of `SKILL.md`) and
  `references/universal-sop.md` (duplicated generic SOP text).
- Trim `SKILL.md` and `README.md` to eliminate duplicated instructions and
  workspace-specific leftovers while keeping `language-notes.md`,
  `testing-patterns.md`, `api-packaging.md`, `runner-reference.md`, and
  `live-verification.md`.

## 0.3.1 - 2026-12-24

- The public package ships **no API Finder data** and no `api-finder/` files.
  Users supply a local Finder tree after install.
- Add `api_finder_store.py discover` (local install prefixes / Docker VMs) and
  `install --from-dir` / `install --from-docker`, with optional `--force`.
  Installed snapshots are encrypted, written under the gitignored local
  `api-finder/` directory and include a manifest.
- `api_lookup.py` reads an installed local snapshot in memory; when none is
  installed it tells the user how to install one instead of guessing.
- Local snapshot encryption and local-only export remain available; the
  embedded default key is obfuscation, not access control.
- Offline tests (20) cover upload installation, encryption/tamper detection,
  API lookup and skill_help.

## 0.2.0 - 2026-12-24

- Thank the `virtuoso-bridge-lite` maintainers and contributors in the README.
- Make SKILL function/keyword names Finder-first: query the local IC 6.1.7
  API Finder snapshot via `scripts/api_lookup.py` before the live CIW Finder;
  fall back for other releases or misses.
- Add `scripts/skill_help.py` to query this skill's CLI commands, harness
  functions, helper scripts and Markdown usage documentation offline.
- The portable installer copies a local `api-finder/` snapshot when present;
  the Cadence documentation snapshot is local-only and excluded from the repo.
- Offline tests are now 18 (API Finder parser/CLI and skill_help coverage).

## 0.1.0 - 2026-12-24

- Initial public, host-neutral skill package for authoring and live-validating
  Cadence Virtuoso SKILL through a configured `virtuoso-bridge-lite` session.
- Offline `.il` scanner, live per-test SKILL harness and JSON CLI report.
- Universal SKILL operation workflow, callable API packaging guidance and
  safety constraints.
- Examples: pure-SKILL clamp suite and read-only `analogLib` database suite.
- Portable installer for any Agent Skills-compatible host.
