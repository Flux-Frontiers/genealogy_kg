# Release Notes -- v0.8.0

> Released: 2026-12-09

GenealogyKG 0.8.0 removes its own copy of the KGRAG adapter. kg-rag 0.23.0's
genealogy adapter now carries everything this one had, including the person
and family counts in `stats()` and the pedigree and network `display()`, and
it is the one kg-rag has always used.

## What changed

**`genealogy_kg.adapter` is gone.** Nothing imported it. The `adapter` extra
stays, because `genkg corpus ingest` registers stores in kg-rag's registry
and `genkg status` reads registration counts from it.

**Dependencies.** The lock carries kg-rag 0.23.0 for the `adapter` extra,
kgmodule-utils 0.34.0, which keeps sentence-transformers below 6, and
filelock 4.4.2.

## Upgrading

Nothing to do for the CLI, the MCP server or KGRAG federation. Code that
imported `genealogy_kg.adapter` should use kg-rag
(`kg_rag.adapters.make_adapter`), version 0.23.0 or later for the genealogy
extras. No rebuild is needed.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
