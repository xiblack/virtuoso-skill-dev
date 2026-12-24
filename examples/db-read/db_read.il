;;; Read-only database example.  Requires the standard analogLib library;
;;; adapt the library/cell/view to match the installation under test.

procedure(vsdevExampleReadSymbolInfo(lib cell view)
  let((cv info)
    cv = dbOpenCellViewByType(lib cell view nil "r")
    unless(cv
      error(sprintf(nil "cannot open read-only: %s/%s/%s" lib cell view)))
    unwindProtect(
      progn(
        info = list(cv~>libName cv~>cellName cv~>viewName)
      )
      dbClose(cv)
    )
    info
  )
)
