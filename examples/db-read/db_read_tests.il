;;; Tests for db_read.il.  Read-only; no library/cell is modified.

vsdevTest("reads analogLib/res/symbol"
  lambda(() vsdevEqual(
    vsdevExampleReadSymbolInfo("analogLib" "res" "symbol")
    list("analogLib" "res" "symbol"))))

vsdevTest("rejects a missing cell with an SKILL error"
  lambda(() vsdevError(
    lambda(() vsdevExampleReadSymbolInfo("analogLib" "vsdevNoSuchCell" "symbol")))))
