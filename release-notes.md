# Release Notes -- v0.10.0

> Released: 2026-12-19

GenealogyKG 0.10.0 ships `genkg` as a Claude Code plugin and closes four gaps
through which details of living people could still reach a reader. Rebuild
any store built by 0.9.0 or earlier.

## What changed

**The `genkg` plugin.** The `plugin/` folder holds a skill, the MCP server
definition and a wrapper that runs the global `genkg` tool. Install it from
the Flux-Frontiers marketplace with `/plugin marketplace add
Flux-Frontiers/KGRAG` and `/plugin install genkg@flux-frontiers`. The README
and `docs/USAGE.md` now install `genkg` with `uv tool install genealogy-kg`,
the copy the plugin runs.

**Living people stay out of packs and exports.** A family with a living
spouse no longer exposes its marriage record lines through `pack` or
`export-swift`. A note that names a living person is left out of node
summaries, packs and both exports; the exports used to stop on such a note
and now drop it and continue. `genkg build --no-wipe` rebuilds in full when
the privacy settings changed or the store holds unredacted data about a
person now treated as living.

**Reading a store never creates one.** Commands that read a store, and the
snapshot commands, exit with an error on an unbuilt folder instead of
leaving an empty `graph.sqlite` behind.

**Dependencies.** Requires kgmodule-utils 0.37.0. The lock carries kg-rag
0.26.0 for the `adapter` extra.

## Upgrading

Rebuild existing stores with `genkg build --source <file>.ged`. A store
built by 0.9.0 or earlier keeps notes that name living people and the
marriage line numbers of families with a living spouse until it is
rebuilt.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
