# SKILL semantics that commonly bite authors

These notes were checked on Cadence Virtuoso 6.1.7 in this workspace, then
used in the bundled examples. They are not a language reference. For API
signatures and version-specific behavior, use the installed Cadence docs (via
the `virtuoso` skill's local-docs workflow) or the live test.

## Forms, returns, and errors

- **`if` takes one then-expression and at most one else-expression.**
  `if(c a b c)` is an error. Use `progn(...)` when a branch has more than one
  expression. `when(cond a b ...)` and `unless(cond a b ...)` accept multiple
  body forms.
- **`prog(...)` normally returns `nil`.** Use `return(value)` inside `prog`, or
  use `let` whose last expression is the result. This was visible in the clamp
  example: `prog` returned `nil`; `let` returned the clamped number.
- **`errset(expr)` returns `(value)` on success and `nil` on error.**
  The error object is in `errset.errset`. Using `sprintf(nil "%L" errset.errset)`
  produces a readable record, e.g.
  `("*Error* vsdevEqual failed: expected 10, got nil")` nested in an error
  record. Read it before the next nested `errset` overwrites it.
- **`errset` only catches SKILL errors.** It does not interrupt an infinite
  loop, sleep, blocking form, or `exit()`. A bridge timeout is an unknown
  outcome, not an assertion failure.
- **Top-level errors during `load()` are reported by the bridge wrapper.** The
  message from `CDS.log` is appended to `load: error while loading file ... at
  line N`. Loading stops at that form: definitions after it are not present.
  The runner uses this wrapper and treats a load failure as exit `2`, not as a
  test failure.
- **A successful `load()` does not prove syntactic validity.** On the
  IC 6.1.7 build used here, `load()` accepted a file missing its final closing
  parenthesis and defined the function anyway. The offline scanner exists to
  catch this class of error; it is not a full parser either.
- **`printf` writes to the CIW, not to the bridge's return value.**
  `execute_skill()` returns the value of the last expression. Assert on return
  values, not on printed text. To inspect CIW output, read the log out of band.
- **`nil` is false; `0` and `""` are true.** In SKILL only `nil` is false. Use
  `numberp`, `stringp`, or an explicit `equal` test for value validation.

## Variables and functions

- **Classic SKILL has one global function namespace.** Loading a file with a
  second `procedure(foo ...)` replaces the previous `foo`. There is no
  automatic reload transaction. Pick distinctive names and use a scratch CIW
  when a collision could affect a user session.
- **`lambda` creates a function object; it is not a call.** `lambda(() ...)`
  must be passed to `funcall`/`vsdevTest`, or the harness will not execute its
  body. The `vsdevTest` API is designed around this.
- **`unwindProtect` cleanup arguments are expressions, not thunks.** This runs
  `dbClose` on both success and error:
  ```skill
  unwindProtect(
    progn(... work ...)
    dbClose(cv)
  )
  ```
  Passing `lambda(() dbClose(cv))` as the cleanup only evaluates the `lambda`
  form and does **not** call it. (Verified on IC 6.1.7.)
- **`let` values need an explicit return expression.** The final expression in
  the body is returned. On the IC 6.1.7 build used here, a `lambda` did **not**
  retain a `let` local after the enclosing function returned: creating
  `lambda(() x)` inside `let((x) x = 5)` and calling it later failed with
  `unbound variable - x`. Do not build `vsdevTest` thunks that capture locals
  from a loop or a helper function; have the thunk call a named global helper
  and pass values explicitly.
- **Use `equal` for value assertions.** It compares numbers numerically
  (`equal(1 1.0)` is `t`), strings by value, and nested lists recursively.
  Floating-point math still needs a tolerance; exact equality is fragile for
  computed analog values.

## Strings and source files

- **Quote literals correctly.** `'(1 2 3)` is a literal list; `list(1 2 3)`
  evaluates its arguments. `list((a b))` means "call a" and is usually a
  mistake; use a quoted list inside a list when you mean data.
- **`sprintf` needs an explicit nil destination** in the idiomatic value-return
  form: `sprintf(nil "expected %L, got %L" expected actual)`. `%L` prints a
  SKILL list/object representation; `%s` prints a string.
- **Use ASCII for source paths and uploaded paths.** In the workspace's Docker
  setup a non-ASCII run directory path made SKILL's `read`/`lineread` fail with
  a confusing syntax error. The runner uploads to an ASCII `/tmp/vsd_*` path for
  this reason. If comments contain Chinese, keep the file itself UTF-8 and
  tested on the target; don't put non-ASCII in paths.
- **Comments are `;` to end of line and `/* ... */`.** The scanner ignores
  delimiters inside both comment forms and inside strings. A semicolon in a
  shell-like `;` habit silently comments out the rest of a line in SKILL too.

## Database and side-effect cautions

- A read-only `dbOpenCellViewByType(lib cell view nil "r")` can succeed where a
  guessed viewType (`"symbol"`) returns `nil`. Verify the view and viewType on
  the actual installation. In a read-only test, close only a handle you opened,
  and close it in an `unwindProtect` cleanup expression.
- `dbClose`, `dbSave`, callbacks, CDF updates, and netlisting can have effects
  beyond the return value. Prefer read-only probes first, verify arguments
  against the live CDF/cellview, and keep mutations in a task-authorized scratch
  area with unique names.
- Do not use a test as a way to "try" destructive cleanup or reset commands.
  `exit`, delete-all helpers, global workspace resets, dialog dismissals, and
  daemon restarts can end or break the user's session. A static warning is a
  prompt to review, not consent to run it.

## Quick debugging sequence

1. Offline check the two files.
2. Re-read the exact live error (`load` line plus `*Error*`, or the FAIL message).
3. Reproduce the smallest expression interactively with
   `virtuoso-bridge eval --stdin` only if it has no side effects.
4. Add or adjust one assertion; rerun the suite.
5. If the request timed out, stop at step 2: reconcile the outstanding request
   before any more live calls.
