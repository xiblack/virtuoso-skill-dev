;;; Tests for clamp.il.  Load clamp.il first; the runner does this for you.

vsdevTest("clamp keeps an in-range value"
  lambda(() vsdevEqual(demoClamp(5 0 10) 5)))

vsdevTest("clamp raises a low value"
  lambda(() vsdevEqual(demoClamp(-2 0 10) 0)))

vsdevTest("clamp lowers a high value"
  lambda(() vsdevEqual(demoClamp(12 0 10) 10)))

vsdevTest("clamp accepts the endpoints"
  lambda(() vsdevEqual(list(demoClamp(0 0 10)
                           demoClamp(10 0 10))
                       list(0 10))))

vsdevTest("clamp rejects a nil argument"
  lambda(() vsdevError(lambda(() demoClamp(nil 0 10)))))

vsdevTest("clamp rejects an inverted range"
  lambda(() vsdevError(lambda(() demoClamp(5 10 0)))))
