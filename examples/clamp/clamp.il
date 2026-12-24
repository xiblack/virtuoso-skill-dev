;;; Small pure-SKILL example for the Virtuoso SKILL Forge harness.
;;; It uses no database or PDK APIs, so its tests are safe on any Virtuoso.

procedure(demoClamp(value low high)
  unless(numberp(value) && numberp(low) && numberp(high)
    error("demoClamp: value, low and high must be numbers"))
  unless(lessp(low high)
    error("demoClamp: low must be less than high"))
  let((out)
    out = value
    when(lessp(out low) out = low)
    when(greaterp(out high) out = high)
    out
  )
)
