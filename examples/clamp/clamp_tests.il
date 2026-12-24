;;; Tests for clamp.il.  Load clamp.il first; the runner does this for you.

vsdevTest("clamp keeps an in-range value"
  lambda(() vsdevEqual(vsdevExampleClamp(5 0 10) 5)))

vsdevTest("clamp raises a low value"
  lambda(() vsdevEqual(vsdevExampleClamp(-2 0 10) 0)))

vsdevTest("clamp lowers a high value"
  lambda(() vsdevEqual(vsdevExampleClamp(12 0 10) 10)))

vsdevTest("clamp accepts the endpoints"
  lambda(() vsdevEqual(list(vsdevExampleClamp(0 0 10)
                           vsdevExampleClamp(10 0 10))
                       list(0 10))))

vsdevTest("clamp rejects a nil argument"
  lambda(() vsdevError(lambda(() vsdevExampleClamp(nil 0 10)))))

vsdevTest("clamp rejects an inverted range"
  lambda(() vsdevError(lambda(() vsdevExampleClamp(5 10 0)))))
