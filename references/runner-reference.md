# Runner reference

`scripts/skilldev.py` is a standalone Python program (Python 3.9+) that uses
the installed `virtuoso_bridge` package. It does not require MCP, a browser, or
any third-party linter. `scripts/skilldev_runtime.il` is the in-Virtuoso half.

## Commands

```sh
# Offline: lexer checks, definition inventory and risky-call warnings
python "$SKILL_DIR/scripts/skilldev.py" check source.il tests.il
python "$SKILL_DIR/scripts/skilldev.py" check source.il --json --strict-warnings

# Live: load source and tests, then run registered tests
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il --load helper.il --json
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il --profile myprof --guard --json
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il --env /path/to/.env
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il --timeout 60
python "$SKILL_DIR/scripts/skilldev.py" test source.il tests.il --keep-remote
```

`check` reads UTF-8 `.il` files; it reports line:column locations. It catches
only delimiter/string/comment structure plus the warnings listed in the script.
It does not resolve symbols, type check, or validate SKILL syntax.

`test` first runs the same check (unless `--no-scan`). A static error prevents
any live request. Warnings are reported but do not prevent the run.

## What the live runner sends

With `RUN_ID = uuid4().hex[:12]`, the remote paths are:

```text
/tmp/vsd_<RUN_ID>_runtime.il
/tmp/vsd_<RUN_ID>_source.il
/tmp/vsd_<RUN_ID>_tests.il
```

The runner then makes these bridge requests, in order:

1. upload the runtime, source, and test files (bridge `upload_file`);
2. load the runtime `.il` (bridge load wrapper; captures `CDS.log` error text);
3. call `vsdevReset()`;
4. load the source `.il`;
5. load the tests `.il`;
6. call `vsdevRun()`;
7. unless disabled, `rm -f` the three unique temporary files.

The load/reset/run requests use `VirtuosoClient.execute_skill(...,
retry_connect=False)`. This is deliberate: a lost reply after a file with
top-level side effects was accepted must not be replayed silently. The runner
never sends a test source to a second CIW.

`--timeout` is passed to **each** bridge request as a whole. It is not a
per-test deadline: `vsdevRun()` runs every registered test in one request. A
slow test can consume the whole budget. The timeout does not cancel code that
is already executing in Virtuoso.

## Exits and JSON

| Exit | Meaning |
| --- | --- |
| `0` | all offline checks passed, or every registered test passed |
| `1` | at least one test failed (or `check` found errors / strict warnings) |
| `2` | setup, upload, static-check, load, connection, parse, or protocol error; no test verdict |

`--json` prints exactly one JSON object on stdout; human-oriented warnings and
bridge diagnostics go to stderr. Consumer code should check the `status` field,
not only the exit code.

A successful live report looks like this (paths shortened):

```json
{
  "schema_version": 1,
  "tool": "virtuoso-skill-dev",
  "version": "0.5.0",
  "run_id": "5822e8f3d918",
  "status": "passed",
  "source": "examples/clamp/clamp.il",
  "tests": "examples/clamp/clamp_tests.il",
  "timeout_seconds": 30.0,
  "summary": {"total": 6, "passed": 6, "failed": 0},
  "results": [
    {"name": "clamp keeps an in-range value", "status": "pass", "message": ""}
  ],
  "error": null,
  "uncertain": false,
  "warnings": [],
  "remote_files": ["/tmp/vsd_5822e8f3d918_runtime.il"],
  "cleanup": "removed"
}
```

Other fields:

- `status` is `"error"` when no test verdict is available. `error` and `phase`
  then explain what failed. `phase` values include `setup`, `upload`,
  `load runtime`, `load source`, `load tests`, `run tests`.
- `uncertain` is `true` when the request may have been accepted but its reply
  was lost (for example a timeout). In that case cleanup is skipped and the
  caller must not resend work or queue another request blindly.
- `summary.total` counts records returned by `vsdevRun()`. A suite with zero
  registered tests is an error, not a green run.
- `results[].message` is the caught SKILL error, usually beginning with the
  assertion helper's message. It is not a traceback from a compiler.
- `warnings` includes static-scan warnings and cleanup notes.
- `cleanup` is `"removed"`, `"kept (--keep-remote)"`, `"not-needed"`, or a
  skipped/failed explanation. The reported `remote_files` exist on the
  Virtuoso host, not on the Python client.

A static failure with `--json` returns a smaller object with `status: "error"`,
`error: "static check failed"`, `errors` (list of strings) and `warnings`; no
live request is made.

## Failure classification

- **`status: "error"`, `uncertain: true`, phase `run tests`, with a timeout in `error`**: the
  request may still be executing. The runner leaves its uploaded files in
  place and does not send cleanup or another load. Do not rerun; inspect the
  CIW and reconcile the original request. The next live call might queue behind
  it or be rejected.
- **phase `load source` or `load tests`**: the bridge reached the load and
  reported an error. The message includes `*Error*` detail from the CIW log when
  available. Fix the file and rerun. Some earlier definitions may remain
  loaded; the runner's next run resets the test registry but cannot undo global
  function redefinitions.
- **test records with `fail`**: the SKILL execution completed and the harness
  caught an error per test. Inspect each `message`. This is not automatically
  evidence of a bug in the source; the assertion may be wrong.

## Errors from `virtuoso_bridge` import / connection

If `virtuoso_bridge` is missing, run the script with the project virtualenv
(for example `../.venv/bin/python`). In the workspace, `.venv/bin/python` is
the tested interpreter. `--env` pins a specific bridge configuration using the
package's runtime env-file selection. Without it, `from_env()` resolves the
workspace `.env` using the bridge's normal rules.

The runner does not call `virtuoso-bridge start`, does not load a daemon setup
file, does not restart or stop anything, and does not call `dismiss-dialog`.

## Offline-only use

`check` is independent of Virtuoso, Cadence libraries, and the bridge. It is
suitable for CI on a repository that ships `.il` sources and test files. A
clean offline check is not a substitute for the live layer: SKILL syntax
coverage and installed-version behavior must be verified with `test` on a host
with a licensed Virtuoso.
