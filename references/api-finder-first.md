# API Finder data first: install and use a local encrypted snapshot

When writing SKILL for an installed Virtuoso, **look up the function or
keyword in the target release's SKILL API Finder data first**. For the tested
IC 6.1.7 environment, a locally installed encrypted snapshot in `api-finder/`
can be queried with [`scripts/api_lookup.py`](../scripts/api_lookup.py) instead
of reopening the CIW Finder for every call. Use the exact
spelling, case, argument order, optional/keyword arguments and return shape in
the Finder data. Do not write public API calls from memory, from a blog, or
from another Cadence release.

**The public package ships no API Finder data** (no `.fnd`, encrypted container
or manifest). After installation the user supplies it: install from an uploaded
`doc/finder/SKILL` directory, or from a local installation/Docker VM discovered
by the helper. The resulting local snapshot is encrypted and read in memory.
The default encryption key is embedded in the public
`scripts/api_finder_store.py`, so the file hides raw documentation from direct
browsing but is **not access control**. If the target is not IC 6.1.7, the
snapshot is not installed, or a name is missing, fall back to the target
installation's live Finder or installed docs. The snapshot never overrides a
different target release.

## Install the local snapshot

Run these from the installed skill directory; `api-finder/` is created locally
and is ignored by git.

```sh
# A) user uploads a doc/finder/SKILL tree (or an existing .enc snapshot)
python scripts/api_finder_store.py install \
  --from-dir /path/to/uploaded/doc/finder/SKILL

# B) discover on the host / in a Docker VM, then install
python scripts/api_finder_store.py discover
python scripts/api_finder_store.py install --from-docker

# If discover lists multiple candidates, name one explicitly:
python scripts/api_finder_store.py install --from-docker virtuoso_ai \
  --container-path /opt/cadence/IC617/doc/finder/SKILL
```

`install --from-dir` accepts a `doc/finder/SKILL` directory or a previously
generated `.enc` file. `discover` searches common install prefixes locally and
safe paths inside Docker containers. `install --from-docker` prefers the IC617
tree if that is the only matching candidate.

The local snapshot contains 34 `.fnd` files, 8,169 entries and 8,019 distinct
names after splitting comma-separated aliases. `api-finder/manifest.json`
records the source, counts and ciphertext checksum. To refresh it, run
`install` again with `--force`. Use `scripts/api_finder_store.py decrypt <dir>`
only for local maintenance and never commit the exported `.fnd` files. If the
snapshot is not installed yet, the workflow must fall back to the Finder below.

## Preferred source after installation

```sh
# default: locally installed <skill>/api-finder/*.enc (decrypted in memory)
python scripts/api_lookup.py schCheck
python scripts/api_lookup.py dbOpen --prefix --limit 20
python scripts/api_lookup.py '^sch.*Label$' --regex
python scripts/api_lookup.py 'phase margin' --description
python scripts/api_lookup.py schCheck --json

# another encrypted snapshot file or a plaintext installed Finder tree
python scripts/api_lookup.py schCheck --finder-dir /path/to/doc/finder/SKILL
```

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

On the IC 6.1.7 snapshot (34 `.fnd` files), there are 8,169 Finder entries and
8,019 distinct names after splitting comma-separated aliases. A static
name-usage scan of `skilldev_netlabel/src/vsnl_netlabel.il` found 56 called
names: 55 have Finder entries; the sole remaining token is the `@optional`
syntax keyword, which is verified in the SKILL language/live probe rather than
the function index. `skilldev_runtime.il` has 25/25 names in the Finder. This
audit is about name presence only; every live-tested behavior still comes from
the tests and evidence.

## Rule of thumb

**Locally installed Finder snapshot first (same target release) → exact name,
syntax and return from that data → syntax keywords from the installed
Language reference or live compile → live test to prove the behavior.**
Refresh or fall back to the live CIW Finder when the release differs or the
entry is missing. If any of these is unavailable, state the gap and keep the
change read-only/minimal instead of inventing an API.
