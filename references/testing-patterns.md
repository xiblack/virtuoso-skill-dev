# Testing patterns

A test suite is a `.il` file that registers zero-argument thunks with
`vsdevTest`. The runner loads the source file first, then the test file, then
calls `vsdevRun()`.

## Minimal loop

`greeter.il`:

```skill
procedure(myTeamGreet(name)
  strcat("hello, " name))
```

`greeter_tests.il`:

```skill
vsdevTest("greets a name"
  lambda(() vsdevEqual(myTeamGreet("Ada") "hello, Ada")))

vsdevTest("rejects a non-string name"
  lambda(() vsdevError(lambda(() myTeamGreet(nil)))))
```

```sh
python "$SKILL_DIR/scripts/skilldev.py" check greeter.il greeter_tests.il
python "$SKILL_DIR/scripts/skilldev.py" test  greeter.il greeter_tests.il --json
```

A **normal return is a pass**, even when the returned value is `nil`. There is
no automatic truthiness check. Use `vsdevTrue`, `vsdevEqual`, `vsdevFail`, or
`error(...)` when you want a value to decide pass/fail.

## What each helper reports

- `vsdevEqual(actual expected)` uses SKILL `equal`. The failure message prints
  both values as `%L`, so lists and nested data are readable. Check the
  direction: expected first in the message is the **second** argument.
- `vsdevTrue(value)` checks only that the value is non-`nil`. It does not treat
  `0` or `""` as false in SKILL; both are non-nil.
- `vsdevFail(message)` is a readable unconditional failure for a branch that
  should not be reached.
- `vsdevError(fn)` passes only if calling the zero-argument `fn` raises a SKILL
  error (returning `nil` normally still fails). Use `vsdevErrorMatch(fn pattern)`
  when the error message text is part of the contract.
- `vsdevNear(actual expected tolerance)` checks numeric proximity
  `|actual - expected| <= tolerance` for floating-point results.

For floating-point results, don't compare exact decimals. A small helper keeps
the message useful:

```skill
procedure(myTeamAssertNear(actual expected tolerance)
  unless(numberp(actual) && numberp(expected) && numberp(tolerance)
    error("myTeamAssertNear: numeric arguments required"))
  unless(lessp(abs(actual - expected) tolerance)
    error(sprintf(nil "expected %g +/- %g, got %g"
                  expected tolerance actual)))
  t
)

vsdevTest("gain is within 0.1 percent"
  lambda(() myTeamAssertNear(myTeamGain(0.01 1000 10) 10 0.01)))
```

## Order, state, and repeatability

- Tests execute and are reported in registration order.
- The registry lives in the live Virtuoso process. `vsdevReset()` clears it;
  the Python runner always resets before loading the new test file. Loading a
  new source can still overwrite previously defined global functions.
- All tests share one SKILL global environment. A test that mutates a global
  must restore it (prefer `unwindProtect`, below) or run last and be documented
  as stateful. Prefer pure functions and fresh local state.
- A test name is for the report only. Duplicate names both run; make names
  unique so the failure output is unambiguous.
- The Python runner does not send each test in a separate request. A timeout
  applies to the whole `vsdevRun()` request. Keep tests short and avoid sleeps.

## Reading the installed system without changing it

Read-only database checks are the safest way to verify that a real Virtuoso API
exists and returns the expected shape. The bundled
[db-read example](../examples/db-read/db_read_tests.il) opens `analogLib/res`
with mode `"r"`, checks `cellName`/`viewName`, and closes the cellview in a
cleanup form:

```skill
vsdevTest("reads analogLib/res/symbol"
  lambda(() vsdevEqual(
    demoReadSymbolInfo("analogLib" "res" "symbol")
    list("analogLib" "res" "symbol"))))
```

The helper uses `unwindProtect` so `dbClose` runs even when an assertion
raises:

```skill
unwindProtect(
  progn(
    info = list(cv~>libName cv~>cellName cv~>viewName)
  )
  dbClose(cv)
)
```

**Cleanup is an expression, not a thunk.** Passing
`lambda(() dbClose(cv))` only constructs a function object and does *not* call
it. `unwindProtect` runs its extra arguments as cleanup forms, on both normal
and error exits. Verify this in the installed release if in doubt.

The example assumes the standard `analogLib` library is available. For a site
or PDK cell, verify the library/cell/view names on that installation first and
keep tests read-only unless the task authorizes a scratch library.

## Side-effecting tests

When a test must create data (for example a scratch library, a cellview, or a
transient output file), make ownership explicit:

1. Use a unique name prefix derived from the test run (not a shared generic
   name such as `testLib` or `tmpCell`).
2. Refuse to overwrite anything you did not create. Avoid broad cleanup calls.
3. Put cleanup in `unwindProtect` with expressions that check the object is
   non-nil; closing/deleting an already-closed handle is an error that can hide
   the real assertion failure.
4. Assert the postcondition *and* that the object you own has been cleaned up
   where that matters.
5. Remove only the objects named by your unique run. Never call a delete-all
   command, never remove a user library/cell, and never save an unrelated
   edited cellview.

Use the existing `virtuoso` skill and its schematic/layout/library references
for supported mutation patterns; this harness does not add a transaction or
rollback layer.

## Testing an error path

```skill
vsdevTest("rejects an inverted range"
  lambda(() vsdevError(lambda(() demoClamp(5 10 0)))))
```

`vsdevError` passes for *any* error. To ensure the correct error, catch it
yourself with `errset`:

```skill
vsdevTest("reports the missing-cell detail"
  lambda(() let((attempt message)
    attempt = errset(myTeamReadSymbol("analogLib" "missing" "symbol") t)
    if(attempt
      error("expected an error but the call succeeded")
      progn(
        message = sprintf(nil "%L" errset.errset)
        unless(rexMatchp("cannot open read-only" message)
          error(sprintf(nil "wrong failure: %s" message)))
      )
    )
  )))
```

Keep the expected text specific enough to distinguish the failure you mean,
but not so specific that an unrelated message formatting change creates noise.

## Review checklist for a contributed test suite

- Source has no top-level operation that the task did not authorize.
- Every test has a distinct name and at least one assertion on observable
  behavior, not just "did not throw".
- Expected and actual are in the right order; lists include order.
- Floating-point comparison uses a tolerance, integers/strings use equality.
- Read-only DB handles are closed, and cleanup runs on failure.
- No GUI form, no `sleep`, no process exit, no module-level shell command, no
  run of a simulator, unless that is explicitly the subject and a human can
  recover the session.
- Tests pass both on a fresh `vsdevReset()` run and when repeated in the same
  Virtuoso process.
