---
name: genkg
description: GenealogyKG (PyPI genealogy-kg, CLI genkg, MCP server genkg) -- a knowledge graph over GEDCOM family-history files, with living-person redaction on by default. Use when the user asks about a GEDCOM or .ged file, a family tree, genealogy or family history; a person's ancestors, descendants, parents, spouse or pedigree; the relationship between two people; births, deaths, marriages or other events by place or period; living people, privacy or redaction (living_cutoff_years, unknown_birth_policy); installing genealogy-kg and its extras; building a .genealogykg store; the genkg CLI (genkg build, query, pack, ancestors, descendants, analyze, status, viz, viz3d, quilt, export-web, export-swift, corpus, snapshot, install-hooks, mcp); the genkg MCP tools (stats, query, pack, get_node, neighbors, get_person, ancestors, descendants, family_tree, analyze_genealogy); node ids such as person:I7; pedigree charts, 3-D family trees or Looking Glass quilts; registering stores with KGRAG; or troubleshooting GenealogyKG.
---

# GenealogyKG (genkg)

GenealogyKG reads GEDCOM 5.5 and 5.5.1 files and builds a knowledge graph in
`.genealogykg/`: `person`, `family`, `event`, `place` and `source` nodes,
lineage and marriage edges, and a sqlite-vec index over a prose summary of
every record. The `genkg` CLI and the `genkg` MCP server read that store.

Use it to answer questions about a family tree:

- Who is in the tree, found by name, occupation, place or note text.
- A person's ancestors and descendants, as JSON or as an ASCII tree.
- Which events happened at a place, and who they belong to.
- The original GEDCOM record lines behind an answer (`pack`).
- The shape of the tree (`analyze`): generation depth, surnames, date coverage.
- Pictures: a 2-D pedigree or network chart, a 3-D tree, a Looking Glass quilt.

Answer through `genkg`. Do not read the `.ged` file with file or search tools:
that bypasses the living-person filter described next.

## Privacy: living people

A GEDCOM file holds personal data about living people. GenealogyKG redacts
living people when it builds a store, and the filter is on by default. Read
this section before you query, quote or export anything.

### The rule

With redaction on, a person is treated as living when both are true:

- The record has no death (`DEAT`) or burial (`BURI`) event.
- The birth year, from the first of `BIRT`, `BAPM` or `CHR`, is later than
  the current year minus `living_cutoff_years`; or the record has no usable
  birth date and `unknown_birth_policy` is `"redact"`.

The settings live in `[tool.genealogykg]` in the `pyproject.toml` of the
store's `--repo` directory:

| Key | Default | Effect |
|---|---|---|
| `living_cutoff_years` | `100` | `0` turns redaction off |
| `unknown_birth_policy` | `"redact"` | `"keep"` keeps people who have no usable birth date and no death or burial event |

`genkg build` has no privacy flag. The settings are applied when the store is
built, so a change takes effect at the next rebuild. `pack` reads them again
on each call to find the records to remove. In Python, pass
`GenealogyKG(..., living_cutoff_years=N, unknown_birth_policy="redact")`.

### What redaction does

- A living person is stored as `person:<xref>` with the name `Living`, the
  summary `Living person; details withheld (living_cutoff_years=N).` and the
  metadata `living: true`, the xref and the sex. The node has no name, dates,
  events, notes, citations or source line numbers.
- Lineage edges are kept, so ancestor and descendant walks pass through the
  person and trees and charts print `Living`.
- The name is replaced by `Living` in the summaries of the person's families,
  parents, spouses and children.
- A family with a living spouse has no marriage event, date or source line
  numbers in the graph.
- A value that names a living person is left out whole, on any record: a
  note, a place, an occupation, a date phrase or a source title.
- `pack` removes every line of a living person's `INDI` record, of the `FAM`
  record of a family with a living spouse, and of any value that names a
  living person. It also removes every submitter (`SUBM`) record, whether redaction
  is on or off.
- `pack` and the exports use the cutoff the store was built with when it is
  stricter than the current one.
- Every query command and MCP tool reads the store as it was built. No tool
  has a switch that shows a redacted person.

### What redaction does not do

- It does not protect the GEDCOM file. Anyone who can open the `.ged` file
  can read it, so keep it out of version control.
- It does not change a store that already exists. A store built with
  `living_cutoff_years = 0`, or by a release before 0.5.0, is unredacted, and
  one built by 0.10.0 or earlier keeps text that names living people, until
  you rebuild it. The MCP server serves a store as it is. `genkg analyze`
  prints `Living people redacted: N` when N is greater than zero.
- It matches a name only when a surname stands with a first name or a
  nickname, as `Given Surname` or `Surname, Given`. Text that uses a first
  name, nickname or surname alone, a name under four characters, or a name
  that could also mean a person who is not living is kept. A living person
  recorded by one word only is matched in notes, not in other values; an
  export still refuses if that word appears anywhere in its output.
- A `Living` node still shows its xref, its sex and its place in the tree.

### Rules for agents

1. Report a redacted person as `Living`. Do not work out who they are from
   relatives, xrefs or notes.
2. Do not set `living_cutoff_years = 0` or `unknown_birth_policy = "keep"`,
   and do not pass `--include-living`, unless the user asks for a private,
   unredacted copy.
3. Before you pass on `query` or `pack` output, check its free text for what
   the filter cannot match: a first name, a nickname or a surname alone that
   means a person who might be living. Leave such a line out.
4. When the user shares a store, have them send `.genealogykg/` without the
   `.ged` file.

### Exports

`genkg export-web` and `genkg export-swift` are the only commands with privacy
flags: `--living-cutoff N` (default: the `pyproject.toml` value),
`--unknown-birth redact|keep` (default `redact`) and `--include-living`. Each
export reads the GEDCOM again under its own cutoff and refuses if the store
holds a person that cutoff treats as living who is not redacted. It quotes
record lines without the lines `pack` removes. After writing, it scans its
output for the names of living people, by the name rule above, and refuses
on a hit. `--include-living` skips all of this and is recorded in the output.

## Install

Install the CLI as a global tool. The Claude Code plugin runs this copy.
GenealogyKG needs Python 3.12 or 3.13.

```bash
uv tool install genealogy-kg                        # genkg, from any directory
uv tool install --force "genealogy-kg[viz,viz3d]"   # reinstall with extras
```

| Extra | Adds | Needed for |
|---|---|---|
| (none) | CLI, MCP server, sqlite-vec index | build, query, pack, lineage, analyze, status, snapshot, exports, mcp |
| `viz` | plotly, pyvis, streamlit | `genkg viz` |
| `viz3d` | PyVista, PyQt5, pyvistaqt, quiltwright | `genkg viz3d`, `genkg quilt` |
| `adapter` | kg-rag | KGRAG registration in `genkg corpus ingest`; registration counts in `genkg status` |

To import GenealogyKG as a library instead, run `pip install genealogy-kg`,
then use `from genealogy_kg import GenealogyKG`.

## Build and refresh a store

Run `genkg build` in the directory that holds the GEDCOM file. The source
file must be inside the `--repo` directory (default: the current directory).

```bash
genkg build --source family.ged     # first build; --source is repeatable
genkg build                         # rebuild from the recorded sources
genkg status                        # build state, sources, counts, source drift
```

The store is `<repo>/.genealogykg/`: `graph.sqlite` (nodes and edges),
`vectors.sqlite` (sqlite-vec index, `BAAI/bge-small-en-v1.5`, 384-d),
`config.json` (the sources of the last build) and `snapshots/`. Sources
resolve in this order: `--source`, then `config.json`, then
`[tool.genealogykg] sources` in `pyproject.toml`.

A build wipes the store, reads every source again, applies the living-person
filter with the current settings and date, and writes the graph and the
vector index. Node ids come from GEDCOM xrefs, so they are the same on every
build of the same file. `--no-wipe` keeps the existing graph, but rebuilds in
full when the privacy settings changed or the store holds, unredacted, a
person who is now living. The GEDCOM file is read in place and is never
copied into the store.

Rebuild after any of these:

- You edit the GEDCOM file. `pack` omits snippets from a changed file, and
  `genkg status` prints `Source files: 1 changed since the build`.
- You change `living_cutoff_years` or `unknown_birth_policy`.
- The store was built by 0.9.0 or earlier.

## CLI reference

Every command takes `--repo DIR` (default `.`). Commands that read the graph
also take `--db PATH`. `XREF` accepts `I7`, `@I7@` or `person:I7`.

| Command | Purpose | Flags that matter |
|---|---|---|
| `genkg build` | Build the graph and the vector index | `--source FILE` (repeatable), `--no-wipe`, `--model`, `--vectors` |
| `genkg query Q` | Ranked nodes as JSON | `-k` (1-100, default 8), `--hop` (0-5, default 1) |
| `genkg pack Q` | GEDCOM records behind a query, as Markdown | `-k`, `-o/--output` |
| `genkg ancestors XREF` | ASCII tree of ancestors | `--generations` (1-50, default 4) |
| `genkg descendants XREF` | ASCII tree of descendants | `--generations` (1-50, default 4) |
| `genkg analyze` | Markdown report: counts, generation depth, surnames, date coverage, hygiene lists | `-o/--output` |
| `genkg status` | Per-genre roll-up when `<repo>/corpora/entries` exists; otherwise this store's state | `--json`, `--root`, `--registry` |
| `genkg viz XREF` | Self-contained HTML chart (`viz` extra) | `--view pedigree\|network`, `--direction descendants\|ancestors`, `--generations`, `--color-by sex\|generation` (default `sex`), `--max-nodes` (2-5000, default 250), `-o/--output` (default `tree.html`) |
| `genkg viz3d [XREF]` | Interactive 3-D viewer window (`viz3d` extra) | `--shape hourglass\|canopy`, `--ancestors` (default 5), `--descendants` (default 4), `--schematic`, `--color-by` (default `generation`), `--preset`, `--width`, `--height` |
| `genkg quilt [XREF]` | Looking Glass quilt image (`viz3d` extra) | The `viz3d` shape flags, plus `-o/--out` (default `renders`), `--preset` (default `16-landscape`), `--cast`, `--fov` (default 14), `--zoom`, `--tip-radius`, `--leaf-size` |
| `genkg export-web` | `catalog.json`, `species.json` and `people/` for the kpress_family web app | `--out DIR` (required), `--force`, the privacy flags |
| `genkg export-swift` | On-device search pack: `family.pack`, `family.vectors`, `manifest.json`, `golden.json` | `--out DIR` (required), `--dtype int8\|float`, `--no-vectors`, `--no-golden`, `--verify`, `--embedder-from DIR`, `--force`, the privacy flags |
| `genkg corpus survey` | Which entries under `corpora/entries/` are built | `--root`, `--genre` (first value only) |
| `genkg corpus ingest` | Build every unbuilt entry and register it with KGRAG | `--genre` (repeatable), `--no-register`, `--force-build`, `--force-register`, `--dry-run`, `--root`, `--registry` |
| `genkg snapshot save [VERSION]` | Save the current metrics; the key is VERSION, or a UTC timestamp when omitted | `--subject`, `--force`, `--branch`, `--tree-hash` |
| `genkg snapshot list` | List snapshots, newest first | `--limit`, `--branch`, `--json` |
| `genkg snapshot show KEY` | Show one snapshot | `--json` |
| `genkg snapshot diff KEY_A KEY_B` | Compare two snapshots (B minus A) | `--json` |
| `genkg install-hooks` | Install a git pre-commit hook; `GENKG_SNAPSHOT=1` on a commit also rebuilds and snapshots | `--force` |
| `genkg mcp` | Start the MCP server | `--transport stdio\|streamable-http`, `--host`, `--port` (default 8765), `--manifest`, `--db`, `--vectors`, `--model` |

`genkg viz3d` and `genkg quilt` take `XREF` from `[tool.genealogykg]
default_xref` when you omit it. `genkg-mcp` is `genkg mcp` under an older name.

## MCP server

The server serves one store: the `--repo` directory it was started with. It
refuses to start when that directory has no `graph.sqlite`. Under the Claude
Code plugin, the server is the globally installed `genkg`, it serves
`.genealogykg/` at the root of the open project, and the tools are named
`mcp__plugin_genkg_genkg__<tool>`, for example
`mcp__plugin_genkg_genkg__get_person`.

| Tool | Use it to |
|---|---|
| `stats()` | Get node and edge counts by kind and relation. Call it first; it loads no model. |
| `query(q)` | Find people, families, events and places by meaning; returns ranked nodes and the edges among them |
| `pack(q)` | Read the GEDCOM record lines behind a query, as Markdown |
| `get_node(node_id)` | Fetch one node of any kind by id |
| `neighbors(node_id)` | Walk one hop: a person's families and events, an event's place, a place's events |
| `get_person(xref)` | Fetch one person by xref; returns `null` when absent |
| `ancestors(xref)` | List ancestors as JSON, each with a `generation` key (1 = parents) |
| `descendants(xref)` | List descendants as JSON, each with a `generation` key (1 = children) |
| `family_tree(xref)` | Render an ASCII tree; `direction` is `"descendants"` or `"ancestors"` |
| `analyze_genealogy()` | Get the Markdown analysis report |

See `references/tools.md` for every MCP tool and its parameters, generated from the server.

Limits: `k` 1-100, `hop` 0-5, `max_nodes` 1-500, `generations` 1-50, query
text 1-500 characters. A value out of range returns an error that names the
range. Defaults: `k=8`, `hop=1`, `generations=4`.

Without the plugin, register the server in the project's `.mcp.json` under
the name `genkg`, with the command `genkg` and the arguments
`["mcp", "--repo", "/absolute/path/to/repo"]`.

### Node ids

| Kind | Id form | Example |
|---|---|---|
| `person` | `person:<xref>` | `person:I7` |
| `family` | `family:<xref>` | `family:F1` |
| `event` | `event:<owner xref>:<TAG>`; a second event with the same tag adds `:2` | `event:I7:BIRT`, `event:F1:MARR`, `event:I1:RESI:2` |
| `place` | `place:<slug>`, lowercase and hyphen-joined | `place:cincinnati-hamilton-ohio-usa` |
| `source` | `source:<xref>` | `source:S1` |

Event tags: `BIRT`, `DEAT`, `BURI`, `BAPM`, `CHR`, `MARR`, `DIV`, `RESI`,
`OCCU`, `IMMI`, `EMIG`, `CENS`. `get_person`, `ancestors`, `descendants` and
`family_tree` take an xref (`I7`, `@I7@` or `person:I7`); `get_node` and
`neighbors` take a full node id.

### Edges

| Relation | Direction |
|---|---|
| `CHILD_IN` | person -> family |
| `SPOUSE_IN` | person -> family |
| `PARENT_OF` | parent -> child |
| `MARRIED_TO` | husband -> wife; stored one way, so follow it in both directions |
| `HAS_EVENT` | person or family -> event |
| `OCCURRED_AT` | event -> place |
| `CITES` | person, family or event -> source |
| `WITHIN` | place -> enclosing place |

`query` and `pack` follow every relation except `CITES` and `WITHIN` unless
you pass `rels`. Dated nodes carry `occurred_start` and `occurred_end` in
`metadata`, as ISO dates or partial dates such as `1874-05`: birth and death
for a person, the event date for an event, the marriage date for a family.

## Workflows

Examples use the fictional Hartwell family from the repository's test fixture.

**Orient.** Call `stats()`, then `analyze_genealogy()`. On the CLI, run
`genkg status`, then `genkg analyze`.

**Find a person.** For a name, call `query("Robert Hartwell", k=5, hop=0)`.
For a description such as `query("chemists born in Cincinnati")`, keep the
default `hop=1`: the top hits are often events, and the hop brings in the
people they belong to. Take the `person:` id you want and call
`get_person("I7")`. To read the GEDCOM records, call `pack` with the same
query. On the CLI, run `genkg query "Robert Hartwell" -k 5 --hop 0` or
`genkg pack "Hartwell marriages" -o context.md`.

**Ancestors and descendants.** Call `ancestors("I7", generations=3)` or
`descendants("I1")` for JSON, or `family_tree("I1", direction="descendants")`
for an ASCII tree. On the CLI, run `genkg ancestors I7 --generations 3` or
`genkg descendants I1`.

**How two people are related.** No CLI command or MCP tool answers this
directly. Call `ancestors` for both people with a high `generations` value.
If one person is in the other's list, that person is a direct ancestor.
Otherwise intersect the ids: the shared ancestors and their `generation`
numbers give the relationship. From Python, `kinship_path` returns the
shortest chain of `PARENT_OF` and `MARRIED_TO` steps:

```python
from genealogy_kg import GenealogyKG
from genealogy_kg.lineage import kinship_path

with GenealogyKG(".") as kg:
    path = kinship_path(kg.store, "person:I12", "person:I1")
```

The result alternates person nodes with `{"relation": "child of"}`,
`"parent of"` or `"married to"` steps. It is empty when the two are unrelated.

**Events by place or period.** Find the place id with
`query("Cincinnati", k=5, hop=0)`. Call
`neighbors("place:cincinnati-hamilton-ohio-usa", rels=["OCCURRED_AT"],
direction="in")` for the events there, then `neighbors("event:I5:BIRT",
rels=["HAS_EVENT"], direction="in")` for an event's owner. An event attaches
to its most specific place. To cover a region, call
`neighbors("place:ohio-usa", rels=["WITHIN"], direction="in")` and repeat for
each enclosed place. `query` and `pack` take no date filter: to narrow by
period, keep the nodes whose `occurred_start` or `occurred_end` falls in it.

**2-D and 3-D views.** Run `genkg viz I1 -o tree.html` for a pedigree chart,
or `genkg viz I1 --view network --color-by generation -o family.html` for the
person and family graph. Run `genkg viz3d I7` for the interactive 3-D viewer,
or `genkg quilt I7 --ancestors 3 --descendants 2` to write a Looking Glass
quilt to `renders/`; add `--cast` to send it to Looking Glass Bridge. The
default hourglass shape draws ancestors as roots and descendants as the canopy.

**Try a public tree.** In a clone of the genealogy_kg repository, run
`genkg corpus ingest --genre samples --no-register`, then
`genkg descendants I0001 --repo corpora/entries/samples/bronte`. The
`corpora/entries/` tree is in the repository, not in the installed package.

**Register stores with KGRAG.** Install the `adapter` extra. Lay the trees out
as `<root>/<genre>/<slug>/<file>.ged`, then run
`genkg corpus ingest --root <root> --dry-run` to preview and the same command
without `--dry-run` to build and register. Each entry is registered as
`genealogy-<genre>-<slug>` with kind `genealogy` and joins the corpora
`genealogy-<genre>` and `genealogy-all`.

## Troubleshooting

| Message or symptom | Cause and fix |
|---|---|
| `No GEDCOM sources configured. Pass --source, or set [tool.genealogykg] sources in pyproject.toml.` | No source is recorded yet. Run `genkg build --source family.ged`. |
| `ValueError: '<file>' is not in the subpath of '<repo>'` from `genkg build` | The source is outside `--repo`. Move the file into the repo directory, or point `--repo` at the file's directory. |
| `genkg: no graph at <path>. Build it before serving it, or point --repo/--db at the built one.` | The MCP server found no store. Run `genkg build`, then reconnect the server. |
| `Error: No graph at <path>. Build it first with 'genkg build --source <file.ged>', or point --repo/--db at a built store.` | The directory was never built, or `--repo` is wrong. Every command that reads a store stops here and creates nothing. Run `genkg build --source family.ged`. |
| `(no such person: person:I999)`, `null` from `get_person`, or `no node with id 'person:I999'` | The xref is not in this store. Find the id with `query`. |
| `stats` reports zero nodes | The store holds an empty `graph.sqlite`, which `genkg ancestors`, `descendants` and `analyze` from 0.9.0 or earlier left in an unbuilt directory. Run `genkg build --source family.ged`. |
| `living-person redaction is on (living_cutoff_years=100) but no GEDCOM sources resolved -- refusing to pack()` | `config.json` is missing and `pyproject.toml` lists no sources. Run `genkg build --source family.ged`. |
| `FileNotFoundError` naming the `.ged` file, from `pack` | `pack` reads the GEDCOM in place. Restore the file at its recorded path, or use `query` and the lineage tools, which need only the store. |
| `` `family.ged` changed since the graph was built; its snippets are omitted. Rebuild the graph. `` | The GEDCOM was edited after the build. Run `genkg build`. |
| People you expect to see are named `Living` | The filter treats them as living; a record with no dates is redacted by default. See "Privacy: living people" before you change a setting. |
| `plotly is not installed. Install viz dependencies with: pip install "genealogy-kg[viz]"` | The `viz` extra is missing. For the global tool, run `uv tool install --force "genealogy-kg[viz]"`. |
| `quilt requires pyvista and quiltwright.` or `viz3d requires PyQt5 and pyvistaqt.` | The `viz3d` extra is missing. For the global tool, run `uv tool install --force "genealogy-kg[viz3d]"`. |
| `kg-rag not installed (needed for registration)` | Install the `adapter` extra, or pass `--no-register`. |
| `N people this export treats as living are not redacted in the store` | The store was built with a looser cutoff than the export uses. Set the values the message names, rebuild, and export again. |
| `living person <xref>'s name appears in <path>` | Text that is not a note, such as an occupation or a source title, names a living person. Edit the GEDCOM, rebuild, and export again. |

## Full reference

`docs/USAGE.md`, `docs/DESIGN.md` and `docs/CORPORA.md` in the genealogy_kg
repository (https://github.com/Flux-Frontiers/genealogy_kg).
