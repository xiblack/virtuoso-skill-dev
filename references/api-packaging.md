# Packaging SKILL as callable functions

Use this when the deliverable is a reusable `.il` helper rather than a test
file. The rule of thumb: **the file should read like an API document with a
small implementation underneath it**. Loading it defines procedures; calling
a procedure does the work.

Before writing any Cadence API call or keyword, use a user-installed local
SKILL API Finder snapshot (`scripts/api_finder_store.py install` populates
`api-finder/`; the public package ships no Finder data) with
`scripts/api_lookup.py` when the target release matches. Use its exact
spelling and syntax; otherwise check the target CIW's SKILL API Finder. See
[api-finder-first.md](api-finder-first.md).
Record in the header comments which source was used when a syntax keyword is
not in the function Finder.

## 1. Header block: the operating manual

Keep this block at the very top of the `.il` file. It is what a user copies
along with the code, so it must contain the load command and the parameter
defaults, not just a description.

```skill
;;; ============================================================================
;;; project_name.il -- one-line purpose
;;; ============================================================================
;;;
;;; PURPOSE
;;;   What this file changes or computes, and what it deliberately does not
;;;   touch.
;;;
;;; LOAD (CIW)
;;;   load("/absolute/path/project_name.il")
;;;
;;; PUBLIC FUNCTIONS AND DEFAULTS
;;;   projectRenameCellByMap(lib cell renameMap
;;;                          @optional (view "schematic") (strict t))
;;;   projectFindNames(lib cell @optional (view "schematic"))
;;;
;;; FORMAL PARAMETERS
;;;   lib, cell   non-empty strings; must already exist.
;;;   view        view name; default "schematic".
;;;   renameMap   non-empty list of (old new) non-empty string pairs.
;;;   strict      boolean; default t.  Document both true and nil behavior.
;;;
;;; RETURN VALUE
;;;   (("changed" 10) ("missing" nil) ("checkErrors" 0) (...))
;;;   Say whether the count is shapes, names, nets, or something else.
;;;
;;; EXAMPLE
;;;   report = projectRenameCellByMap("myLib" "myCell"
;;;              '(("OLD" "NEW")))
;;;   ; Undo:
;;;   report = projectRenameCellByMap("myLib" "myCell"
;;;              '(("NEW" "OLD")))
;;;
;;; SIDE EFFECTS AND SAFETY
;;;   State which object is edited, which view is opened, whether it saves,
;;;   how changes are closed on error, and what is intentionally untouched.
```

Put the signature with `@optional` defaults in the header **and** above every
public procedure. Keep comments truthful when the signature changes.

## 2. Signatures and defaults

SKILL supports default values on trailing optional arguments (verified on
IC 6.1.7):

```skill
procedure(projectRenameCellByMap(lib cell renameMap
                               @optional (view "schematic") (strict t))
  ...)
```

- Required arguments come first and are never given magic defaults.
- Optional arguments are booleans, view names, or small scalars where a
  default is obvious. If an option has a dangerous default (for example a
  delete or merge operation), make the safe choice the default and document
  the other branch.
- Do not hide state in global variables. A caller who reads the signature
  must know the entire input.
- Validate before side effects: non-empty strings, list shape, duplicate keys,
  conflicting targets, allowed boolean values. Give the parameter name and
  the bad value in the error.
- If a caller can pass a mapping that may merge two objects, reject that by
  default. Offer an explicit, separately named option/function only when the
  user truly asked for the destructive behavior.

```skill
procedure(projectRequireString(paramName value)
  unless(stringp(value) && strlen(value) > 0
    error(sprintf(nil "project: %s must be a non-empty string; got %L"
                  paramName value)))
  t
)

procedure(projectRequireBool(paramName value)
  unless(equal(value t) || equal(value nil)
    error(sprintf(nil "project: %s must be t or nil; got %L"
                  paramName value)))
  t
)
```

## 3. Return a report, not a bare success flag

Use a named association list for anything a caller may inspect:

```skill
list(
  list("changed" changedCount)
  list("missing" missingNames)
  list("checkErrors" checkErrors)
  list("checkWarnings" checkWarnings)
)
```

Document the fields and units. `nil` fields must have a stated meaning (for
example: "no check ran because no object changed"). Callers can use
`(cadr (assoc "changed" report))`.

For a mutation operation, also document:

- whether the procedure saves, and what happens on check failure;
- whether it closes the cellview on every path;
- how to restore the previous state (usually a reverse map);
- whether it is idempotent when the target names already exist.

## 4. Wrapper and core pattern

A file-level wrapper opens/validates/saves/closes; a core procedure works on
an already-open `cv` and does not save. This gives callers both "one call"
and "I already have a cellview" paths.

```skill
; Validate everything that can be checked without opening a cellview first.
procedure(projectRenameCellByMap(lib cell renameMap
                                 @optional (view "schematic") (strict t))
  let((cv)
    projectValidateMap(renameMap)
    projectRequireString("lib" lib)
    projectRequireString("cell" cell)
    projectRequireString("view" view)
    projectRequireBool("strict" strict)
    cv = dbOpenCellViewByType(lib cell view "schematic" "a")
    unless(cv error(sprintf(nil "cannot open %s/%s/%s" lib cell view)))
    unwindProtect(
      progn(
        ; Do not save if the checker reports errors.
        projectApplyAndCheck(cv renameMap strict view)
      )
      when(cv dbClose(cv))
    )
  )
)
```

Keep the actual algorithm in small procedures with one purpose each. In
particular, do not make a "wrapper" that copies the algorithm from the core
path; future fixes must only have one place to go.

Remember that `unwindProtect` takes **cleanup expressions**, not a thunk:
`when(cv dbClose(cv))` works; `lambda(() dbClose(cv))` does not call the
function. If closing must happen on both success and errors, do it in the
cleanup expression.

## 5. Usage document

Every delivered SKILL needs a human-readable note next to it (normally
`README.md`). Keep it short but complete:

1. One-paragraph purpose and what it does not change.
2. A parameter table: required/optional, type, default, semantics.
3. A commented minimal example for each public entrypoint. Include the
   restore/undo call for a mutation.
4. Result fields and an example value.
5. How to load it in the CIW and how to call it through the bridge.
6. Offline/live test commands and the evidence path.
7. Side-effect, check/save, and cleanup rules.

The source header and the README parameter table must agree. When the
signature changes, update both in the same change.

## 6. Final reply checklist

When you give the SKILL to the user:

- [ ] Say whether loading it has side effects (normally: no, it only defines
      procedures).
- [ ] Show the public signature with defaults in prose or a fenced block.
- [ ] Show a minimal **commented** call and, for a mutation, its undo.
- [ ] Link the `.il` file and the usage/README section.
- [ ] Report the offline check and live test result separately.
- [ ] Mention a destructive scope or unsupported object class explicitly
      rather than leaving it implicit.

## 7. Tests for callable APIs

At minimum test:

- the default-argument call (the signature a user will copy);
- one explicit non-default (for example `strict nil` or a non-default view);
- invalid required arguments and invalid optional booleans before mutation;
- a round-trip: apply, read back, reverse, read back;
- no-op/idempotence behavior and the report fields;
- the check/save path and whether an error leaves the old state intact.
