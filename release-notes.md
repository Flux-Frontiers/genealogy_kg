# Release Notes -- v0.11.0

> Released: 2026-12-26

GenealogyKG 0.11.0 hides text that names a living person by less than their
full recorded name, in every field of a GEDCOM file. Rebuild any store built
by 0.10.0 or earlier.

## What changed

**More ways of naming a living person are caught.** A surname together with a
first name, middle initials, a nickname, a recorded married name or a
husband's surname now counts, in either order. The check covers places,
occupations, date phrases, source titles, citations, addresses and custom
tags as well as notes. A value that names a living person is left out of the
graph, of `pack` and of both exports.

**What is still not caught.** A first name, nickname or surname alone is not
matched, nor is a name that could also mean someone who is not living. A
living person recorded by one word only is matched in notes, not in other
fields, where the word is more often a place or another surname.

**The store's cutoff holds.** `pack` and the exports apply the living-person
settings the store was built with wherever those are stricter than the
current ones. A cutoff passed only to the build used to be forgotten.

**Web export.** When a person's record leaves lines out, `numbers` gives the
line number of each line kept, so a reader can number them correctly.

**Codex and dependencies.** The `genkg` plugin also installs in Codex.
Requires kgmodule-utils 0.40.0, with which the MCP server starts in a project
that has no store and answers each call with an error until one is built. The
lock is refreshed for security fixes.

## Upgrading

Rebuild existing stores with `genkg build --source <file>.ged`, then run any
web or app export again. `genkg build --no-wipe` also rebuilds in full when
the store predates these rules. On very large files, collecting living
people's names takes longer than before: about 25 seconds, up from 15, for a
48 MB file.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
