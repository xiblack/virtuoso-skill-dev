# Live verification record

## 2026-12-24 — Cadence Virtuoso 6.1.7-64b

Environment on the test host (macOS, Docker container `virtuoso_ai`):

| Item | Value |
| --- | --- |
| Virtuoso (from `getVersion()` in the live CIW) | `6.1.7-64b`, build 11/09/2015 |
| Bridge | `Virtuoso Bridge v1.0.0`, daemon on `localhost:65432`, authentication on |
| Python runner | `.venv/bin/python` 3.13.3 |
| virtuoso-bridge-lite checkout | `6e4552e` (plus this workspace's local wiki/Docker patches) |
| Skill under test | `skills/virtuoso-skill-dev`, version 0.1.0 (live harness code unchanged since 0.1.0; helper scripts and docs added) |

The bridge was connected to a running Virtuoso process before these commands.
No simulation, schematic, symbol, layout, or PDK operation was part of this
verification. Both examples use pure SKILL or read-only `analogLib` access.

### Static pass

```sh
python skills/virtuoso-skill-dev/scripts/skilldev.py check \
  skills/virtuoso-skill-dev/examples/clamp/clamp.il \
  skills/virtuoso-skill-dev/examples/clamp/clamp_tests.il \
  skills/virtuoso-skill-dev/examples/db-read/db_read.il \
  skills/virtuoso-skill-dev/examples/db-read/db_read_tests.il
```

Result: exit `0`, four files, four definitions total (one in each source file),
**0 errors, 0 warnings**.

### Live passes

| Suite | Command | Result | Exit |
| --- | --- | --- | --- |
| `examples/clamp` | `skilldev.py test clamp.il clamp_tests.il --json` | `status: passed`, run `5822e8f3d918`, summary 6/6, cleanup `removed` | 0 |
| `examples/db-read` | `skilldev.py test db_read.il db_read_tests.il --json` | `status: passed`, run `029d46666928`, summary 2/2, cleanup `removed` | 0 |

The clamp suite checks in-range, low, high, endpoint, nil-argument, and
inverted-range cases. The db-read suite opens `analogLib/res/symbol` read-only,
checks the returned `libName`/`cellName`/`viewName` list, verifies a missing
cell raises an SKILL error, and relies on its `unwindProtect` cleanup to close
the cellview. The second run's missing-cell path may print a `*Warning*` to the
CIW; it does not change the test verdict.

### Deliberate failure path

A temporary source/tests pair was run after the passing suites:

| Scenario | Observed | Exit |
| --- | --- | --- |
| Assertion mismatch: expected 9, actual 8 | `status: failed`, run `6d9d7176daa4`, 0/1 passed, message `vsdevEqual failed: expected 9, got 8`, cleanup `removed` | 1 |
| Top-level `error("deliberate load failure")` at line 2 | `status: error`, phase `load source`, run `caa21221fea1`, cleanup `removed`, message includes the line number and `*Error* deliberate load failure` from `CDS.log` | 2 |
| Source file missing its last `)` | static check: `...:1:10: error: unclosed '('`; the `test` command refused to send a live request and returned exit 2 | 2 |

The failing assertion's error object was rendered as:

```text
("error" 9787 t nil ("*Error* vsdevEqual failed: expected 9, got 8"))
```

The load-error text included both the load location and the real message:

```text
load source failed: *Error* load: error while loading file - "..._source.il" at line 2
| *Error* deliberate load failure
```

This is the behavior the runner relies on instead of treating `load` returning
`t` as proof that the file ran completely. Earlier in development, an unclosed
form was accepted by `load()` itself on this release, which is why the static
delimiter check exists.

### Cleanup observation

After the passing runs, a direct container check reported zero `/tmp/vsd_*`
files left:

```sh
docker exec virtuoso_ai sh -c 'ls /tmp/vsd_* 2>/dev/null | wc -l'
# 0
```

A separate `--keep-remote` exercise confirmed that flag leaves exactly the
three reported `/tmp/vsd_<id>_{runtime,source,tests}.il` files and reports
`cleanup: "kept (--keep-remote)"`. Those test files were removed after the
check. `--env <workspace>/.env` was also exercised for the passing clamp run.

### Limits of this record

- No timeout was injected into the live CIW. Recovering from a timed-out
  request is deliberately left to out-of-band inspection; the runner's
  no-retry/uncertain path is covered by code review, not by an attended test
  that would leave the shared CIW blocked.
- Only Virtuoso 6.1.7-64b was tested. A green run here is not evidence for
  IC 6.1.8, IC 23.1, or another site's environment.
- The db-read example depends on the standard `analogLib/res` cell; a site
  without it should adapt the example to its own installation.
- These are functional tests of the harness and a handful of common SKILL
  behaviors. They are not an electrical acceptance test, a syntax conformance
  suite, or a sandbox validation.

Re-run the two example commands on any new release and record the date,
Virtuoso version, run IDs, and any changed behavior here before claiming
support.
