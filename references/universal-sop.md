# Universal SKILL operation SOP

Use this checklist for **any** SKILL task delivered through this skill:
one-off `eval`/`load`, a reusable helper library, schematic/layout/Maestro
automation, or a domain package such as a net-label renamer. A domain SOP is
an instance; it may add stronger checks but may not weaken these. The longer
rationale and examples are in [the skill README](../README.md).

## Universal constraints

- [ ] **Scope:** authorized library/cell/view, mutation vs read-only, and
      acceptance criteria are explicit. Ask when a mutation's scope is missing.
- [ ] **Target:** connection, CIW, Virtuoso release and bridge profile are
      confirmed; never guess from an old run.
- [ ] **API Finder first:** if the user has installed a local SKILL API Finder
      snapshot (public packages ship no Finder; install with
      `scripts/api_finder_store.py install --from-dir` or `--from-docker`),
      prefer it through `scripts/api_lookup.py` when it matches the target
      release. Otherwise use the target CIW's Finder or installed `.fnd`
      data. Fall back to installed docs or a minimal live probe; syntax
      keywords are checked in the Language reference/live compile. Record
      which source was used.
- [ ] **Read-only inventory:** names, counts, types, connectivity, pins/ports
      and current state are captured before any write.
- [ ] **Isolation:** mutation runs in a scratch/private CIW where possible;
      backup/restore path exists. Do not touch another user's edits.
- [ ] **Ownership:** only create/modify/delete objects you own; no broad
      delete/reset/cleanup.
- [ ] **Passive load:** reusable files define procedures only; no top-level
      rename/save/delete/launch/simulation side effects.
- [ ] **Explicit inputs:** all inputs are formals; defaults use
      `@optional (name default)` and appear in the signature and docs. No
      hidden operational globals. Dangerous options default to the safe branch.
- [ ] **Validate first:** non-empty strings, list shape, duplicate keys,
      target collisions and boolean switches are rejected before mutation.
      Return a structured report, not only `t`/`nil`.
- [ ] **Check before save:** run the domain's applicable check (`schCheck`,
      `dbCheck`, or documented equivalent); save only when error count is zero.
      State whether the API saves; on failure leave persisted state intact.
- [ ] **Close and preserve errors:** close what you opened on every path.
      Capture `errset.errset` before a close/cleanup that may reset it and
      re-raise the original message afterwards. Test message text.
- [ ] **Verify:** read back the saved object and compare expected vs actual
      counts/connectivity/parameters/check status. A save return is not proof.
- [ ] **Rollback:** have a documented inverse/restore point before mutation;
      if impossible, say so. Verify after rollback; never hide a failure.
- [ ] **Uncertainty:** timeout/lost reply = unknown outcome. Do not retry,
      dismiss a dialog, purge or restart. Inspect and reconcile first.
- [ ] **Namespace:** distinctive project prefix; avoid `vsdev*` and common
      names. Loading can overwrite globally.
- [ ] **Layer honesty:** report static/offline, live functional, and electrical
      checks separately. Do not call a functional test an electrical sign-off.
- [ ] **Evidence:** target/version, command/run-id, inputs/defaults,
      before/after values, check counts, failures, recovery. No tokens,
      secrets or proprietary PDK content in public docs/evidence.
- [ ] **Handoff:** source header (purpose, load, signatures/defaults, params,
      returns, side effects/safety, commented example) + README parameter
      table + commented call + undo notes + offline/live commands.

## Authoring workflow

1. Define scope, non-goals and pass/fail criteria.
2. Confirm bridge status, target CIW and Virtuoso release.
3. Verify APIs from the local API Finder snapshot first
   (`scripts/api_lookup.py`); if the release differs, the snapshot is absent,
   or the name is not found, use the target CIW's Finder. When unavailable,
   use installed docs or a minimal probe and record the fallback. Use exact
   Finder syntax and check keywords separately.
4. Design public entrypoints/formals/defaults, validation, report fields,
   save/close behavior and undo before coding.
5. Put source and tests in separate files. Loading is passive.
6. Run `scripts/skilldev.py check` offline. Treat it as a lexer gate only.
7. Run live tests on a fixture the test owns, read-only checks first.
   Cover defaults, overrides, invalid arguments, no-op/partial, check/save
   failure, round-trip and cleanup. Verify the fixture is restored.
8. Review all constraints above; apply the stronger domain checks and record
   residual limits.
9. Update source header, README parameter table/example, undo notes and
   evidence; rerun checks and rebuild the archive after signature/doc edits.

## Operating workflow

1. Confirm authorization, target and scope; isolate (scratch CIW) and backup.
2. Load the file in the intended CIW; confirm entrypoints/version. Loading
   must not execute work.
3. Inventory the target read-only and save the before-state.
4. Build inputs and choose defaults explicitly. Check collisions/omissions
   against the inventory. Use strict defaults unless partial behavior is
   explicitly intended and recorded.
5. Apply the smallest authorized change. Wrapper vs core decision: a wrapper
   may open/check/save/close; an already-open `cv` requires the core function
   plus your own `dbSave`.
6. Verify saved state against the before inventory and expected values.
7. If wrong, use the documented inverse and re-verify. If uncertain, stop.
8. Record the report and before/after evidence; clean only owned temporary
   objects/files; disclose unverified layers or remaining risk.

## Stop before a mutating request if

- authorization, target or view is unclear;
- live connection, release or docs assumptions do not match;
- a dialog is present or the timeout budget is insufficient;
- a conflict has no documented resolution.

After a timeout or lost reply, stop until the original outcome is reconciled.

## Minimum evidence record

```text
Target: host/profile, Virtuoso version, lib/cell/view
Scope: allowed objects/operations, read-only or mutating
SKILL: path/version, public entrypoint + formals/defaults
Preflight: before counts/names/connectivity/pins
Checks: offline result; live run ID + test counts; domain check counts
Mutation: report fields, saved yes/no, warnings
After: counts/names/connectivity/parameters
Recovery: undo command/map or why not available
Remaining limits: untested layers, conflicts, timeouts, cleanup
```

## Domain adaptation

A domain SOP must specify its own object model, preflight checks, check/save
semantics and rollback. For example, a wire-label rename package additionally
checks all current net and pin names, calls `schCheck` after changing
`theLabel`, and provides a reverse-map rollback. Those are stronger rules for
that domain; the universal constraints and the authoring/operating workflow
above still apply unchanged.
