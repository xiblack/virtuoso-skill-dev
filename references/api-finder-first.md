# API Finder first: source of SKILL function and keyword names

When writing SKILL for an installed Virtuoso, **look the function or keyword up
in the CIW's SKILL API Finder first**. Use the exact spelling, case, argument
order, optional/keyword arguments and return shape shown by the Finder for the
target release. Do not write public API calls from memory, from a blog, or
from another Cadence release.

## Where the Finder is

On the tested IC 6.1.7 installation, the CIW documentation says:

- In the CIW, choose **Tools → Finder**. The window is the *Cadence SKILL API
  Finder*.
- From a UNIX shell, start it with `cdsFinder`.
- The Finder reads the installed Cadence data from
  `<install>/doc/finder/SKILL/<category>/*.fnd` (for example
  `.../doc/finder/SKILL/Schematics/skcompref.fnd` and
  `.../doc/finder/SKILL/DFII_SKILL/skdfref.fnd`).
- It can also load customer data via `CDS_FINDER_PATH`.

Menu names can differ between releases. If the menu is not where expected, use
the Finder/Help search in that release or the installed `.fnd` data; do not
substitute a guessed API because the menu moved.

## How to query it

1. Search the exact name first (e.g. `schCheck`, `dbOpenCellViewByType`).
   Try a prefix (`^dbOpen`), suffix (`Label$`), case-sensitive filter, or a
   broader category when the exact search misses.
2. Highlight a result and read the **syntax** and description. Use **More
   Info** (or Enter) for the complete argument/return/examples page.
3. Copy the syntax exactly into the source; note the function name and, for
   important code, the Finder category/file and target release in your notes.
4. For automation or when the GUI is unavailable, use the installed-doc
   route from `virtuoso` skill: `virtuoso-bridge doc-info`, `skill-find`,
   `skill-info`, `doc-search` (after making the documentation roots
   discoverable). If those commands still cannot find docs, inspect the
   target's `.fnd` data or open the CIW Finder; say that this was what you
   checked. A miss is not proof that an API does not exist.
5. `isCallable('foo)` / `getd('foo)` only establish that a name is bound in the
   live process. They do **not** prove argument order, defaults, or semantics.
   Use them as a supplement to the Finder/docs, not as the primary source.

For example, the IC 6.1.7 Finder data contains:

```text
schCheck(d_cvId) => l_errors / nil
dbOpenCellViewByType({gt_lib|nil} t_cellName lt_viewName
                     [t_viewTypeName [t_mode [d_contextCellView]]])
                     => d_cellView / nil
```

## Keywords versus functions

The Finder is a **function** index. Language syntax/keywords such as
`procedure`, `let`, `if`, `when`, `unless`, `foreach`, `lambda`, and
`@optional (name default)` may be documented in the SKILL Language reference
instead of appearing as Finder function entries. Treat that as a separate
source:

- confirm the form/keyword in the installed SKILL Language documentation, or
- validate it with a minimal live compile/run probe on the target release;
- in the file header, say which source was used (Finder for API functions,
  language reference/live probe for syntax keywords).

Do not use a Finder miss for a syntax keyword as evidence that the keyword is
invalid, and do not present a syntax keyword as a Finder function.

## Audit of the bundled examples in this workspace

On the IC 6.1.7 installation used for verification, the installed
`doc/finder/SKILL/**/*.fnd` data has 7,997 function entries. A static
name-usage scan of `skilldev_netlabel/src/vsnl_netlabel.il` found 56 called
names: 52 are Finder entries; the remaining four are the standard language
constructs `assoc`, `cadr`, `member`, and the `@optional` syntax keyword,
which were verified in the SKILL language/live probe rather than the Finder
function index. `skilldev_runtime.il` had 24/25 names in the Finder; the one
exception is the standard `cadr` primitive. This audit is about name presence
only; every live-tested behavior still comes from the tests and evidence.

## Rule of thumb

**Published API name from Finder first → signature/return from Finder → syntax
keywords from the installed Language reference or live compile → live test to
prove the behavior in this release.** If any of these is unavailable, state
the gap and keep the change read-only/minimal instead of inventing an API.
