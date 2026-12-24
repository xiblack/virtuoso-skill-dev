;;; Virtuoso SKILL Forge runtime harness.
;;;
;;; This file runs inside the selected Virtuoso process.  It deliberately uses
;;; only a small, classic-SKILL surface so it works on old IC releases too.
;;; The Python runner loads this file, calls vsdevReset(), loads the source and
;;; test files, and finally calls vsdevRun().
;;;
;;; Test functions report failure by calling error().  Assertion helpers below
;;; do that for the common cases.  A normal return value (including nil) means
;;; the test passed; the harness is about exceptions, not return-value truth.

(setq vsdevTests nil)

;;; Drop registrations from a previous run.  Loading a source or test file may
;;; still redefine ordinary SKILL functions: classic SKILL has one global
;;; function namespace, so this harness is not a sandbox.
procedure(vsdevReset()
  setq(vsdevTests nil)
  t
)

;;; Register one test.  NAME is shown in the report; FN is a zero-argument
;;; function object or symbol.  Registration order is preserved by vsdevRun().
procedure(vsdevTest(name fn)
  unless(stringp(name)
    error("vsdevTest: test name must be a string"))
  setq(vsdevTests cons(list(name fn) vsdevTests))
  t
)

;;; Assert structural equality.  NUMBERS compare numerically under equal();
;;; use a tolerance explicitly for floating-point work.
procedure(vsdevEqual(actual expected)
  unless(equal(actual expected)
    error(sprintf(nil "vsdevEqual failed: expected %L, got %L" expected actual)))
  t
)

;;; Assert that VALUE is non-nil.
procedure(vsdevTrue(value)
  unless(value
    error("vsdevTrue failed: value is nil"))
  t
)

;;; Fail with a caller-supplied message.
procedure(vsdevFail(message)
  error(sprintf(nil "vsdevFail: %s" message))
)

;;; Assert that calling the zero-argument FN raises a SKILL error.  This is
;;; useful for checking rejected arguments without letting the error escape.
procedure(vsdevError(fn)
  if(car(errset(funcall(fn) t))
    error("vsdevError failed: call completed without an error")
    t
  )
)

;;; Run every registered test in registration order.  Returns a SKILL list of
;;; ("PASS"|"FAIL" name message) records.  Errors are caught per test, but a
;;; hang, exit(), or a blocking dialog cannot be contained by errset.
procedure(vsdevRun()
  let((results item result name fn message)
    foreach(item reverse(vsdevTests)
      name = car(item)
      fn = cadr(item)
      result = errset(funcall(fn) t)
      if(result
        progn(
          results = cons(list("PASS" name "") results)
        )
        progn(
          message = if(errset.errset
                       sprintf(nil "%L" errset.errset)
                       "unknown SKILL error")
          results = cons(list("FAIL" name message) results)
        )
      )
    )
    reverse(results)
  )
)
