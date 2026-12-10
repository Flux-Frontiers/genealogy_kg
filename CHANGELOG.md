# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.9.0] - 2026-12-10

### Added

- **`GenealogyKG` takes `embedder=`.** A caller that serves several KGs, such
  as kg-rag, passes the embedder it already holds, and `GenealogyKG` loads no
  model of its own. Without it, nothing changes: the default model loads on
  first use.

### Changed

- **Requires kgmodule-utils 0.35.0**, whose `KGModule` takes `embedder=`. The
  lock also moves kg-rag to 0.24.0.

## [0.8.0] - 2026-12-09

### Removed

- **`genealogy_kg.adapter`.** kg-rag federates GenealogyKG through its own
  adapter, which since kg-rag 0.23.0 carries this one's person and family
  counts in `stats()` and its pedigree and network `display()`. Nothing
  imported this copy. The `adapter` extra stays: `genkg corpus ingest` and
  `genkg status` use kg-rag's registry.

### Security

- **The lock carries filelock 4.4.2**, clearing 30 Dependabot alerts on
  filelock, and kgmodule-utils 0.34.0, whose `[semantic]` extra keeps
  sentence-transformers below 6. The `adapter` extra's lock moves to
  kg-rag 0.23.0. Floors are unchanged.

## [0.7.0] - 2026-11-24

### Added

- **`genkg status` says when a GEDCOM changed since the build.** A single
  store's status now ends its sources with one line: `Source files: unchanged
  since the build`, the files edited or missing since, or that the store has
  no hashes recorded. With kgmodule-utils 0.32.0, `pack()` omits the snippets
  of a GEDCOM whose bytes changed since the build instead of serving lines the
  graph does not describe, which is how a scrub that shifts line numbers
  (#31) could misalign an old store. Rebuild existing stores to record the
  hashes (fleet sweep item 97).

- **An Art Techno logo.** The hourglass: the root person is the die,
  ancestors widen above in copper and descendants below in gold, with the
  tagline LINEAGE AS A GRAPH. `scripts/build_logo.py` draws the mark, a 64 px
  icon and a banner as SVG under `assets/` and writes the PNGs. The README
  shows the banner at the top, by absolute raw URL so PyPI shows it too, and
  the docs site shows the icon as its header logo and favicon
  (`docs/assets/`, set in `mkdocs.yml`).

### Changed

- **Dependencies.** The kgmodule-utils floor is 0.32.0, for
  `stale_sources()`. The lock carries kgmodule-utils 0.32.0 and kg-rag 0.19.2
  (the `adapter` extra), written with Poetry 2.4.3, and
  `tests/test_lock_markers.py` fails if the lock would install two versions
  of a package on Linux, macOS or Windows.

## [0.6.0] - 2026-11-02

### Added

- `export-web` cuts the surname-less remainder of a family into houses, so
  a file with no surnames (a biblical genealogy) plants as groves instead of one
  `unknown` line. A house is named for its head, the father (or, with no
  father recorded, the mother) of at least three children, and holds their
  descent, father first, down to the next head. Families with surnames
  export unchanged.
- A documentation site at https://flux-frontiers.github.io/genealogy_kg/:
  `docs/*.md` rendered by mkdocs-material (`mkdocs.yml`, a new
  `docs/index.md` home page), built `--strict` on pull requests and deployed
  to GitHub Pages from main by `.github/workflows/docs.yml`. `make
  docs-install`, `make docs` and `make docs-serve` build it locally.

### Changed

- Development status is now Beta (PyPI classifier `4 - Beta`), and the
  README's status note is cut down to what works today.

### Security

- **The `viz3d` extra floors quiltwright at 0.17.0**, the first quiltwright
  release that floors Pillow at 13.0.0, so the extra cannot pull Pillow
  12.3.0 and its 41 advisories in through it.
- **Lock refresh** (#35): Pillow 13.0.0, Streamlit 1.66.1, certifi
  2026.10.23, filelock 4.2.7, setuptools 84.2.1 and virtualenv 21.15.2;
  quiltwright 0.17.0.
## [0.5.0] - 2026-10-27

### Changed

- **BREAKING: living-person redaction is on by default.** An unset
  `[tool.genealogykg] living_cutoff_years` now means 100 years
  (`config.DEFAULT_LIVING_CUTOFF_YEARS`); `0` turns redaction off.
  `unknown_birth_policy` now defaults to `"redact"`, so people with no usable
  birth date and no death or burial record are treated as living. Stores
  built before this change keep their unredacted nodes until rebuilt.
- **Rebuild every store over `corpora/entries/`.** Scrubbing the submitter
  records shifted line numbers in 88 committed trees, and a store built
  from the old file returns misaligned `pack()` snippets until rebuilt.
  `export-web` and `export-swift` pick up the same default cutoff.

### Fixed

- **`pack()` no longer leaks the submitter's contact details.** A `SUBM`
  record (name, postal address, phone, email) usually sits just above the
  first `INDI`, inside that person's snippet padding, and was returned even
  with redaction on. `GedcomExtractor.private_spans()` (formerly
  `living_spans()`) now covers submitter records, and `pack()` clips them
  whether or not redaction is on.

### Added

- **`scripts/scrub_submitters.py`** cuts every `SUBM` record in a GEDCOM file
  to `1 NAME Withheld`, in place and idempotently. `fetch_corpora.sh` runs it
  over everything it fetches, and the committed `corpora/entries/` trees have
  been scrubbed.
- README section "What this repository holds": the filter covers tool
  output, not the committed files.

## [0.4.0] - 2026-10-26

### Changed

- **BREAKING: the MCP server is built on `kg_utils.mcp`**, the fleet's shared
  server base (`kgrag_priv` MCP centralization plan, step 2). Needs
  kgmodule-utils 0.29.0: the floor is
  `kgmodule-utils[semantic,sqlite-vec,mcp]>=0.29.0`, and its `[mcp]` extra
  replaces the direct `mcp` pin. Tools take the canonical names
  every fleet KG server shares, with no aliases: `graph_stats` -> `stats`,
  `query_genealogy` -> `query`, `pack_genealogy` -> `pack`, plus the new
  `get_node` and `neighbors`. `get_person`, `ancestors`, `descendants`,
  `family_tree` and `analyze_genealogy` keep their names. Ten tools, the
  canonical five first. `query` and `pack` now take `hop`, `max_nodes` and
  `rels`.
- **`genkg mcp`** is the standard command (`--repo`, `--db`, `--vectors`,
  `--model`, `--transport stdio|streamable-http`, `--host`, `--port`,
  `--manifest`). `sse` is gone. `genkg-mcp` stays and is the same command.
  The graph is opened per session and closed after, and a repo with no store
  is refused instead of served empty.
- **Living-person redaction is tested on every canonical tool**: `query`,
  `pack`, `get_node` and `neighbors` aimed at a redacted person return no
  trace of their name or dates over MCP.
- **BREAKING: `GenealogyKG.stats()` returns the fleet stats shape**
  (kgmodule-utils 0.29.0's `KGModule.stats()`): `{"kind", "nodes": {"total",
  "by_kind"}, "edges": {"total", "by_rel"}}`. The snapshot, analysis, status
  and adapter readers moved with it, so snapshots and `genkg status` report
  what they did before.

## [0.3.0] - 2026-10-23

### Added

- **The hourglass family tree** (`genealogy_kg.hourglass`), now the default
  shape for `genkg quilt` and `genkg viz3d`. The focal person and spouse(s)
  are the trunk at ground level, ancestors the roots below, descendants the
  canopy above. Every limb is a kinship edge. `--ancestors` (default 5) and
  `--descendants` (default 4) cap the generations drawn.
- `--shape hourglass|canopy` on `quilt` and `viz3d`; `shape`,
  `max_ancestors` and `max_descendants` on `scene.build_family_tree_scene`.
- **`genkg export-web`**: the web orchard's data for The Knowledge Press: The
  Family. `catalog.json` (lines, people, families, cross-line marriages,
  places), `people/<xref>.json` (each person's page with GEDCOM record
  lines) and `species.json`.
- **`genkg export-swift`**: the family app's on-device search pack
  (`family.pack`, `family.vectors`, `manifest.json`, `golden.json`) in the
  `kg_utils.devicepack` format, with `--verify` and `--embedder-from`.
- Both exports require the living-person filter: each re-reads the GEDCOM
  under its own cutoff, refuses a store that is not redacted to match, and
  scans its own output for living people's names before writing anything.

### Changed

- `genkg quilt` and `genkg viz3d` draw the hourglass by default. Pass
  `--shape canopy` for the previous descent-only tree. The library's
  `build_family_tree_scene` still defaults to `shape="canopy"`.
- `kgmodule-utils` floor raised to 0.28.0 for `kg_utils.devicepack` and
  `SqliteVecBackend.iter_vectors()`, which `export-swift` uses. Relocked onto
  kg-rag 0.17.2.

## [0.2.2] - 2026-09-29

### Removed

- **The `__enter__` override is gone** (`kgrag_priv` sweep item 5).
  It existed only to narrow `KGModule.__enter__`, which was typed to
  return the base class, so `with GenealogyKG(...) as kg:` lost the subclass
  surface under `ty`. kgmodule-utils 0.23.0 returns `Self`, so the
  workaround is redundant; `ty` is clean without it.
- **The local `bounded_int` and `require_query` are gone** (`kgrag_priv`
  sweep item 52). This module was the fleet's reference implementation, and
  kgmodule-utils took both over; they now come from `kg_utils.validation`.
  `query()` and `pack()` no longer validate themselves: the base class does,
  against the `max_k`, `max_hop`, `max_max_nodes` and `max_query_len` class
  attributes, which are set from this package's constants. The overrides
  stay for the genealogy edge defaults and living-person redaction.

### Changed

- **Stricter integer checks.** The SDK's `bounded_int` rejects a bool, a
  non-integral float and a string with a `ValueError`. The local copy
  compared only the range, so `k=True` passed as 1, `k=2.5` passed, and
  `k="5"` failed with a raw `TypeError`.
- **Fleet dependency floors raised to the latest releases and relocked:**
  `kgmodule-utils` to `>=0.26.0`, `quiltwright` to `>=0.16.0` and `kg-rag`
  to `>=0.17.0`.

- **Fleet dependency floors raised and relocked** (`kgrag_priv` sweep item 46):
  `kgmodule-utils` to `>=0.23.0`. The three packages released on 2026-09-20 and put
  every consumer's lock behind them within hours; this is the routine
  currency bump that follows.

- **The `kg` Poetry group is gone** (`kgrag_priv` sweep item 50, phase 1).
  It held `doc-kg` and `pycode-kg`, tools this repo runs but never imports. Under the fleet's
  "tools are global" rule a tool is installed once with `uv tool` and is
  never a dependency of the repo; 20 of 22 clones were carrying their own
  copy, and every copy was a lock entry that drifted on each release.

- **Fleet dependency floors raised and relocked** (`kgrag_priv` sweep item 49,
  tier 1): `kg-rag` to `>=0.16.0`, `quiltwright` to `>=0.15.0`, `pycode-kg` to
  `>=0.27.1`, and the `ruff` floor from `>=0.4.0` to `>=0.15` inside the
  existing `<0.16` cap. `kgmodule-utils` rides up to 0.22.0 and `mcp` to
  1.30.0 in the lock.
- **`mcp` floor raised from `>=1.0.0` to `>=1.3.0`**, keeping the `<2` cap
  (`kgrag_priv` sweep item 47). `genkg-mcp` passes both `instructions=` and
  `lifespan=` to `FastMCP`, and 1.3.0 is the first release whose `FastMCP`
  accepts either; `mcp.server.fastmcp` does not exist at all below 1.2.0. The
  lock already resolved far above it, so the floor was wrong rather than the
  environment.

## [0.2.1] - 2026-09-18

### Changed

- **`kgmodule-utils` floor raised to `>=0.22.0`** (was `>=0.20.0`), and
  `quiltwright` to `>=0.14.1` (was `>=0.10.0`) in the `viz3d` extra. 0.22.0
  makes the viewer's Cast to Looking Glass sweep quiltwright's standard
  35-degree view cone instead of the preset's full cone, which for the 16"
  landscape is 50 -- wider than reliably fuses, so hard edges on a family
  tree's limbs ghosted where a quilt rendered by `genkg quilt` itself held.
  Nothing in this repo changes; the fix arrives through
  `kg_utils.viz3d.qt.cast_scene_to_looking_glass`, which `genealogy_kg.viz3d`
  calls.

  The quiltwright pin moves because `kgmodule-utils[viz3d-qt]>=0.22.0`
  requires `quiltwright>=0.14.1` transitively. Poetry would have resolved that
  regardless; declaring it keeps `pyproject.toml` honest about the real floor.


## [0.2.0] - 2026-09-08

### Fixed

- **`genkg snapshot save VERSION` accepted a release tag and discarded it.**
  `capture_genealogy()` took neither `key` nor `subject` and passed neither to
  the base, so every snapshot was keyed on whatever the base fell back to: a
  UTC timestamp, or -- on this repo's `kgmodule-utils>=0.18.1` floor -- the git
  tree hash. That hash is read before `git add` stages the snapshot, so it names
  a tree that is never committed and cannot be resolved afterwards.

  The same defect was found and fixed in `ftree_kg` and `diary_kg`. It was
  missed here because the floor was never raised past 0.18.1 and because two
  tests asserted the tree-hash keys as though they were intended.

  `capture_genealogy()` now takes `key` and `subject` and forwards both by
  name; `snapshot save` passes `key=VERSION` and gains `--subject`. An omitted
  VERSION still yields a timestamp, which is the right answer for a family tree
  that has no release tag.

### Changed

- **`SnapshotManager.__init__` is gone**, replaced by the `package_name` class
  attribute added in `kgmodule-utils` 0.20.0. Its entire body forwarded to
  `super()` to change one string.

- **The floors on `kgmodule-utils` move from `>=0.18.1` to `>=0.20.0`** in all
  three places. 0.19.0 is where snapshots stopped being keyed on the tree hash,
  and 0.20.0 supplies the `package_name` class attribute this module now uses.

- The module docstring no longer claims snapshots are "keyed by git tree hash,
  like every other KG in the fleet"; that stopped being true fleet-wide at
  `kgmodule-utils` 0.19.0. `get_previous()`'s docstring no longer describes its
  argument as a tree hash.

- **The `doc-kg` and `pycode-kg` tooling pins** now floor on doc-kg 0.26.0 and
  pycode-kg 0.27.0, the releases that retired those packages' own snapshot
  overrides.


## [0.1.0] - 2026-08-30

First published release. Everything below shipped at once, so this entry
covers Phases 1 through 5 of the plan in `docs/DESIGN.md` plus the
codebase-hardening pass that followed.

Note on numbering, because two schemes collide here: `docs/DESIGN.md` labels
its plan phases `0.1.0` through `0.5.0`. Those are milestones in that plan,
**not published versions** -- none of them was ever released. This 0.1.0 is
the first version of `genealogy-kg` to exist as a package, and it contains
all five.

### Fixed

- `gedcom.py` now trims trailing whitespace-only bytes from the copy handed
  to ged4py, whose line grammar rejects the blank line after `0 TRLR` that
  several exporters emit. Only trailing bytes are trimmed, so no real
  record's byte offset moves and `GedcomFile.spans()` -- which reads line
  numbers from the untouched file on disk -- is unaffected. This is what
  lets the already-committed
  `corpora/entries/fictional-characters/lord-of-the-rings-family-tree/` entry
  parse rather than raise.
- `temporal.iso_date()` returned a malformed date string for a day the
  Gregorian calendar does not have (30 February, from a mistyped source
  record) because nothing validated the final year/month/day triple. It now
  returns `None`, matching how it already handled impossible Julian dates.
- `scene.py`'s schematic renderer had three compounding geometry bugs, all
  visible on the Bronte/Kennedy/Royal demos: the root/spouse generation sat
  flush with `z=0` (reads as buried, not planted -- a trunk's founding
  couple is not literally underground); branch/twig connectors used
  PyVista's `line_width`, a screen-space pixel width rather than a world
  unit, so they thinned to invisible on zoom-out and made leaves look
  unconnected from any wood; and `tip_radius`/`leaf_size`/`branch_reach`
  were single constants tuned against corpus-scale trees, so a 9-person
  family (Bronte) rendered as an overlapping blob of near-touching spheres.
  `family_tree_positions()` now raises the root/spouse ring to
  `ROOT_RING_HEIGHT_FRACTION` (12% of trunk height, still below where the
  first family limb branches) and scales `branch_reach`/cluster spacing by
  a population-based `size_scale`; `build_family_tree_scene()` applies the
  same `size_scale` to `tip_radius`/`leaf_size` and renders schematic
  connectors as real 3-D tube geometry (`PolyData.tube()`) instead of line
  width. Affects both `--schematic` and organic (`grow_tree`) modes, since
  both consume the same positions.
- `GenealogyKGAdapter.query()` and `pack()` raised `AttributeError` on every
  call: they name `KGKind.GENEALOGY`, which only arrived in kg-rag 0.15.0,
  while the `adapter` extra floored at `>=0.14.0` and resolved to 0.14.0. The
  adapter imported cleanly and failed on first use, so nothing caught it
  through Phases 1-3 -- it has no test coverage. Floor raised to
  `kg-rag>=0.15.0`, which also makes `ty` pass again.

### Changed

- The `viz3d` extra floors `quiltwright` at `>=0.10.0`, up from `>=0.8.0`,
  and `docs/DESIGN.md` names the same number. Declared unmarked, per
  FLEET_STANDARDS.md; the `; python_version < '3.13'` marker that older
  quiltwright pins needed has been obsolete since 0.4.0 widened
  `requires-python`, and none survived here. 0.10.0 moved `QuiltSpec`,
  the presets, `save_quilt` and `cast_quilt` out of the PyVista backend
  into `quiltwright.quilt` and `quiltwright.bridge`, but keeps
  package-level and `quiltwright.lfd` re-exports, so the four names
  `cmd_viz.py` and `viz3d.py` import from the top level are unaffected.
  The relock also carries `plotly` 6.9.0 -> 7.0.0.
- CI's `test` job installs the `viz3d` extra and runs pytest under
  `xvfb-run -a`, with `xvfb`, `libgl1`, `libglx-mesa0` and `libxrender1`
  from apt. The extra was previously left out because the runner has no
  Qt/GL libraries, on the reasoning that the affected tests degrade via
  `pytest.importorskip("pyvista")`. They do -- which meant the six scene
  tests skipped on every single CI run rather than failing, and `scene.py`
  had no runtime coverage in CI at all. The recipe is copied from
  `quiltwright`'s `tests.yml`, which solved the same problem for the same
  render stack. Coverage rises to 86.9%, comfortably over the 80% gate.
- `analysis/genealogy_kg_analysis_*.md`, written by `pycodekg analyze`, is
  gitignored. The fleet is split -- `pycode_kg`, `doc_kg` and `quiltwright`
  track their dated reports, `gutenberg_kg` ignores them -- and this repo
  had no opinion either way, so the directory appeared unannounced after
  any analyze run. It now matches how the repo already treats
  `docs/CODEBASE_REVIEW.md`.
- `GeorgeWashington+Family+Small.ged` is dropped from `corpora/entries/`
  rather than fixed. It was recorded as having a truncated header; it is in
  fact, byte for byte, a saved Google Groups HTML error page, and upstream
  `D-Jeffrey/gedcom-samples` carries the identical broken content, so
  re-fetching from the documented source cannot repair it. The corpus is
  therefore 97 trees, not 98.
- `kgmodule-utils` was declared at `>=0.18.0` in the core dependency and the
  `viz` extra but `>=0.18.1` in `viz3d`. Harmless at resolve time, since the
  resolver takes the maximum, and still the defect FLEET_STANDARDS.md rule 4
  names: a reader cannot tell which number is the real requirement. All
  three now read `>=0.18.1`, and `pycode-kg` moves to `>=0.24.1`.
- The `viz` extra pulls `kgmodule-utils[viz]` rather than hand-listing
  `pyvis`. The renderer is `kg_utils.viz.build_graph_html`, so the SDK owns
  that dependency; hand-listing a render stack while never depending on the
  SDK extra where the code lives is what left `diary_kg`'s `viz3d` extra
  dead (`FLEET_STANDARDS.md`).
- `lineage.tree_data()` is extracted from `ascii_tree()`, which now renders
  it, and `life_span()` is public. The pedigree chart draws the same walk, so
  the ASCII art and the 2-D chart agree by construction instead of being two
  independent walks kept in step by hand. `--generations` moves to
  `cli/options.py`, shared with `viz`. ASCII output is unchanged.
- `renders/` is gitignored: `genkg viz` output runs to megabytes because the
  rendering library is inlined, and it is reproducible from the corpus.
- Console scripts are `genkg` and `genkg-mcp`, following `gutenkg`'s short
  form; `genealogykg`/`genealogykg-mcp` never shipped. The hook's opt-in
  variables are `GENKG_SNAPSHOT` / `GENKG_SKIP_SNAPSHOT`. The package
  (`genealogy_kg`), store directory (`.genealogykg`) and
  `[tool.genealogykg]` table are unchanged; kg-rag keys on the directory.
- `.gitignore` drops the `**/.<kind>kg/lancedb*` patterns, a leftover from
  before the fleet moved to sqlite-vec; nothing writes those paths any
  more. First PyCodeKG and DocKG snapshots of this repo are checked in
  under `.pycodekg/snapshots/` and `.dockg/snapshots/`.

### Added

- `genkg status` now reports on the whole corpus rather than a single store.
  `collect_corpus_status()` walks `corpora/entries/`, reading node and edge
  counts straight from each entry's own `.genealogykg/graph.sqlite` (so the
  command works with no kg-rag installed) and folding in registration counts
  from the KGRAG registry when the `adapter` extra is present. Rendered as a
  per-genre table, with `--json` for machine use, `--root` to point at
  another corpus and `--registry` to override the registry path. With no
  `corpora/entries/` tree present it falls back to the previous single-store
  report.
- `genkg quilt`/`genkg viz3d`'s `XREF` argument is now optional: if omitted,
  it falls back to `[tool.genealogykg] default_xref` in `pyproject.toml`
  (`config.load_default_xref()`), erroring clearly if neither is set. A repo
  built against one family's own GEDCOM no longer needs its root xref typed
  on every invocation.
- `Makefile` gains `famous-bronte`/`famous-kennedy`/`famous-royal`/
  `famous-trees`: build a `.genealogykg` store from a public GEDCOM sample
  and open it in `genkg viz3d --schematic`. `fetch-corpora` pulls the
  samples via `scripts/fetch_corpora.sh`.
- `corpora/entries/`: 97 public GEDCOMs tracked in the repo as
  `<genre>/<slug>/<file>.ged` across ten genres -- the sole exception to
  "GEDCOMs are never committed" (`docs/CORPORA.md`, `.claude/CLAUDE.md`).
  It began as `corpora/vendored/`: three trees (`bronte.ged`,
  `washington.ged`, `EnglishTudorRoyalFamily.ged`), each checked
  person-by-person for anyone born after 1920 with no recorded death.
  `royal92.ged` was vendored and then removed on that same check -- its
  root (William the Conqueror, d. 1087) looks historical, but growing his
  descent line walks straight into the living modern British and European
  royal families -- and the Kennedy tree was ruled out the same way. That
  per-file audit is what the living-person filter replaced: redaction now
  happens at the query/pack/MCP boundary
  (`GedcomExtractor.is_living()`, enforced through `pack()`), which is what
  let the corpus grow to its present size with both of those trees in it.
  See `corpora/entries/NOTICE.md`.
- Phase 4: 2-D family-tree diagrams, behind the `viz` extra. `viz.py` supplies
  only the genealogy vocabulary -- kinds, colours, shapes, tooltip fields --
  over the fleet's shared renderer, the same split `pycode_kg.graph_html` uses
  for a code graph. `network_html()` draws the ontological view: the
  person/family topology around someone, grown by hops from a root rather than
  truncated to an arbitrary slice, with each relation its own edge colour and
  the membership edges muted beneath `PARENT_OF`/`MARRIED_TO`.
  `pedigree_figure()` draws the semantic view, a plotly descent chart in the
  same orientation as `ascii_tree()` -- root on top, a row per generation, one
  box per person with name and lifespan. `genkg viz <xref> --output tree.html`
  writes either, self-contained, with `--view pedigree|network`,
  `--direction`, `--generations`, `--color-by sex|generation` and
  `--max-nodes`. `GenealogyKGAdapter.display()` renders both into a KGRAG
  viewport (`SEMANTIC` the descent chart from a progenitor, `ONTOLOGICAL` the
  network), falling back to the base placeholder card on non-Streamlit
  backends and when the extra is absent rather than failing the visualizer.
  Nothing in `viz.py` is imported outside those two entry points, so a bare
  install never pulls `plotly` or `pyvis`; a subprocess test asserts it,
  because this environment has the extra installed and would otherwise hide
  the regression.
- Phase 4 colours are chosen against colour-vision deficiency and tested for
  it, not reviewed by eye. Sex uses Okabe-Ito blue/orange: the obvious
  blue/rose pairing measures fine on a normal-vision monitor and collapses to
  dE 7 -- one colour -- for a protanope, where blue/orange holds dE 30 across
  all three dichromacies and survives greyscale printing. Generation uses
  ColorBrewer RdBu with a neutral pivot, diverging in luminance per arm rather
  than hue alone, lifting the worst adjacent step from dE 9 to dE 16. Shape
  carries sex independently of colour, always, including under `--color-by
  generation`: square for male, circle for female, as printed pedigrees have
  done for a century. Tests simulate each dichromacy (Machado 2009) and assert
  a CIELAB floor between any two swatches a reader must separate. 33 new tests
  (116 total).
- Phase 3: hygiene and analysis. `WITHIN` edges give every comma-separated
  `PLAC` level its own `place` node (`Cincinnati, Hamilton, Ohio, USA` ->
  `Hamilton, Ohio, USA` -> `Ohio, USA` -> `USA`), excluded from the
  default expansion rels like `CITES`. `[tool.genealogykg]
  living_cutoff_years` (or `GenealogyKG(living_cutoff_years=N)`) redacts
  people without a death record born within N years of today to a bare
  `Living` node, withholds their name from every other node's prose, and
  drops a living couple's marriage details; off unless set. Julian dates
  convert to Gregorian at day precision via `convertdate`. `person` nodes
  carry a `surname` metadata key. `analysis.py` and
  `GenealogyKG.analysis()` produce the data behind a fuller `analyze()`
  report: generation depth, surname distribution, date coverage per kind,
  people with no family links, places with no hierarchy, redacted count.
  `snapshots.py` records those metrics over `kg_utils.snapshots`, with
  people/families/events/places deltas; `genkg snapshot
  save|list|show|diff` and `genkg install-hooks` (quality checks on
  every commit, snapshot only under `GENKG_SNAPSHOT=1`). 25 new
  tests (83 total).
- Phase 2: `ancestors`/`descendants`/`kinship_path` lineage walks over
  `GraphStore`, and `ascii_tree()`/`FamilyTree` -- a pure-ASCII
  (`+--`/`` `-- ``/`|`, never Unicode box-drawing) family-tree renderer
  whose `__repr__`/`__str__` print the tree directly. `genkg
  ancestors`/`descendants` and the new `family_tree` MCP tool both use
  it. `GenealogyKGAdapter` (this repo's `adapter` extra, and `kg-rag`'s
  own `KGKind.GENEALOGY` registration) reads `node["relevance"]["score"]`
  and `node["snippet"]`, the shape `kg_utils.pipeline.KGModule` actually
  returns -- verified live, and pinned with tests, against a sibling
  adapter that assumed the pre-refactor shape and silently degrades
  every federated hit (see `kgrag` CHANGELOG.md 0.14.0-successor entry).
  17 new tests (58 total).
- Phase 1: `build`, `query`, `pack`, `analyze` and `status` work end to
  end. `GedcomExtractor` emits the full graph model from docs/DESIGN.md
  (person/family/event/place/source nodes; CHILD_IN/SPOUSE_IN/PARENT_OF/
  MARRIED_TO/HAS_EVENT/OCCURRED_AT/CITES edges, derived exactly once from
  each FAM record). `temporal_keys()`/`person_temporal_keys()` derive the
  fleet temporal contract from every GEDCOM date qualifier (ABT/CAL/EST/
  BEF/AFT/BET/FROM/TO/PERIOD). 45 tests, including the acceptance test
  that `pack()` returns the original GEDCOM record with correct line
  numbers, and an integration suite against the torture-test (ANSEL,
  every 5.5 tag), royal92 (no GEDC header) and pres2020 (BOM) corpora.
- Repository skeleton per fleet conventions: Poetry/PEP 621 packaging with
  `dev` and `kg` groups, ruff/ty/pytest/detect-secrets pre-commit chain, CI
  with a wheel smoke test, tag-driven release workflow with PyPI trusted
  publishing.
- `docs/DESIGN.md`: graph model, temporal mapping, package layout and the
  phased plan.
- `tests/fixtures/sample.ged`: a fictional three-generation GEDCOM 5.5.1
  family exercising `ABT`, `BEF`, `AFT` and `BET ... AND` dates, `CONT`/`CONC`
  notes, hierarchical places and source citations.
- Source modules with their public signatures; bodies raise
  `NotImplementedError` until Phase 1.
- `scripts/fetch_corpora.sh` and `docs/CORPORA.md`: public GEDCOM test
  corpora (D-Jeffrey/gedcom-samples, the GEDitCOM torture test, the Gramps
  sample) fetched into the gitignored `corpora/`, with provenance, licence
  and a parse survey (105 of 108 files read by ged4py 0.5.2).
