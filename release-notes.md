# Release Notes -- v0.9.0

> Released: 2026-12-10

GenealogyKG 0.9.0 lets a caller hand `GenealogyKG` the embedder it already
holds. kg-rag serves many KGs from one process; with this release it can pass
its one embedder to GenealogyKG instead of letting each store load its own
copy of the model.

## What changed

**`GenealogyKG` takes `embedder=`.** The new keyword-only argument accepts any
`kg_utils.embedder.Embedder`. When it is given, queries and builds use it and
no model loads. When it is left out, nothing changes: the default model loads
on first use, as before.

**Dependencies.** Requires kgmodule-utils 0.35.0, whose `KGModule` takes the
embedder. The lock carries kg-rag 0.24.0 for the `adapter` extra.

## Upgrading

Nothing to do. Existing calls, the CLI and the MCP server work unchanged, and
no rebuild is needed.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
