"""genealogy_kg/module.py

GenealogyKG -- KGModule over GEDCOM files. Storage, indexing, ``query()``
and ``pack()`` come from ``kg_utils.pipeline.KGModule``; this class supplies
the extractor, the kind, the genealogy edge set as the default expansion
relations, the extra ``text`` index column, and lineage helpers.

Author: Eric G. Suchanek, PhD
License: Elastic 2.0
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from kg_utils.embedder import Embedder
from kg_utils.pipeline import KGModule
from kg_utils.semantic import DEFAULT_MODEL
from kg_utils.specs import BuildStats, QueryResult, SnippetPack
from kg_utils.store import GraphStore
from kg_utils.validation import bounded_int

from genealogy_kg.analysis import analyze_graph, render_report
from genealogy_kg.config import (
    load_living_cutoff,
    load_sources,
    load_unknown_birth_policy,
    save_sources,
)
from genealogy_kg.extractor import EDGE_KINDS, LIVING_NAME, GedcomExtractor, _xref
from genealogy_kg.gedcom import GedcomFile
from genealogy_kg.lineage import FamilyTree, ascii_tree
from genealogy_kg.lineage import ancestors as _walk_ancestors
from genealogy_kg.lineage import descendants as _walk_descendants
from genealogy_kg.validation import (
    MAX_GENERATIONS,
    MAX_HOP,
    MAX_K,
    MAX_MAX_NODES,
    MAX_QUERY_LEN,
    normalize_xref,
)

#: Relations followed by default during query/pack expansion. ``CITES`` is
#: excluded so a hit on a person does not drag every census page in with it,
#: and ``WITHIN`` so a hit on a country does not drag in every place inside it.
DEFAULT_GENEALOGY_RELS: tuple[str, ...] = tuple(
    r for r in EDGE_KINDS if r not in ("CITES", "WITHIN")
)

#: Raised when the rules for what names a living person change, so a build
#: with ``wipe=False`` does not keep text that the old rules let through.
_NAME_RULES = 2

#: Holds what a build was run with, in the graph's own SQLite file. A wipe
#: clears nodes and edges only, so the row lasts until the next build.
_BUILD_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS genealogy_build (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
)


def _redact_snippet_overlaps(
    pack: SnippetPack, private_spans: dict[str, dict[str, tuple[int, int]]]
) -> SnippetPack:
    """Strip every private line from every snippet.

    A snippet's own node is never a private record -- a redacted person and
    a family with a living spouse carry no span, and submitter records get
    no node, so ``pack()`` cannot ground one directly. This closes the other
    paths: a legitimate neighbor's context-padded window can run past its
    own record into the next one in the file, which may be one of those
    records, and a record that is not private can hold a line that names a
    living person.

    :param pack: The result from ``super().pack()``.
    :param private_spans: From :meth:`~genealogy_kg.extractor.GedcomExtractor.private_spans`.
    :return: *pack*, mutated in place and returned for convenience.
    """
    for node in pack.nodes:
        snippet = node.get("snippet")
        if not snippet:
            continue
        file_spans = private_spans.get(snippet.get("path"))
        if not file_spans:
            continue
        start = snippet["start"]
        lines = snippet["text"].split("\n")
        kept = [
            line
            for offset, line in enumerate(lines)
            if not any(lo <= start + offset <= hi for lo, hi in file_spans.values())
        ]
        if len(kept) != len(lines):
            snippet["text"] = "\n".join(kept)
    return pack


def _privacy_settings(extractor: GedcomExtractor) -> str:
    """Return an extractor's privacy settings in the form a build records them.

    :param extractor: The extractor a build runs with.
    :return: The living cutoff, the unknown-birth policy and the version of
        the name rules, as JSON.
    """
    return json.dumps(
        {
            "name_rules": _NAME_RULES,
            "living_cutoff_years": extractor.living_cutoff_years,
            "unknown_birth_policy": extractor.unknown_birth_policy,
        },
        sort_keys=True,
    )


class GenealogyKG(KGModule):
    """Knowledge graph over one or more GEDCOM files.

    :param repo_root: Repository root; ``.genealogykg/`` is created under it.
    :param db_path: SQLite graph path (default ``.genealogykg/graph.sqlite``).
    :param vectors_path: sqlite-vec path (default ``.genealogykg/vectors.sqlite``).
    :param sources: GEDCOM files to index, relative to ``repo_root``. When
        ``None``, resolved from ``.genealogykg/config.json`` or
        ``[tool.genealogykg] sources`` at build/status time.
    :param model: Sentence-transformer model name.
    :param living_cutoff_years: Redact people without a death record born
        within this many years of today; ``0`` turns redaction off. When
        ``None``, resolved from ``[tool.genealogykg] living_cutoff_years`` at
        build time; unset there too means
        :data:`~genealogy_kg.config.DEFAULT_LIVING_CUTOFF_YEARS`.
    :param unknown_birth_policy: How to handle people without a usable birth
        date or death/burial evidence: ``"keep"`` or ``"redact"``. When
        ``None``, resolved from ``[tool.genealogykg] unknown_birth_policy``;
        unset there redacts the person.
    :param embedder: An embedder to use in place of loading ``model``; a
        caller that serves many KGs passes the one it already holds.
    """

    _default_dir = ".genealogykg"
    # The base class validates query() and pack() arguments against these.
    # They are set from this package's constants, which the CLI's ranges and
    # these docstrings cite; the query cap is tighter than the SDK default.
    max_k = MAX_K
    max_hop = MAX_HOP
    max_max_nodes = MAX_MAX_NODES
    max_query_len = MAX_QUERY_LEN

    def __init__(
        self,
        repo_root: str | Path,
        db_path: str | Path | None = None,
        vectors_path: str | Path | None = None,
        *,
        sources: list[Path] | None = None,
        model: str = DEFAULT_MODEL,
        living_cutoff_years: int | None = None,
        unknown_birth_policy: str | None = None,
        embedder: Embedder | None = None,
    ) -> None:
        super().__init__(repo_root, db_path, vectors_path, model=model, embedder=embedder)
        self.sources = sources
        self.living_cutoff_years = living_cutoff_years
        self.unknown_birth_policy = unknown_birth_policy

    def build(self, *, wipe: bool = False) -> BuildStats:
        """Build the graph, persisting the sources this instance was given.

        Every later ``GenealogyKG(repo_root=...)`` construction -- one per
        CLI invocation, one per MCP server startup -- resolves its own
        ``sources`` via :func:`~genealogy_kg.config.load_sources`, which
        falls back to ``.genealogykg/config.json``. Without this override,
        only ``genkg build``'s own explicit ``save_sources()`` call writes
        that file; a store built by calling ``.build()`` directly leaves it
        missing, so a later instance resolves ``sources=[]`` -- silently,
        since ``query``/``pack``/``get_person``/etc. only need the already-
        built SQLite and work fine regardless. The one place this bites is
        ``pack()``'s living-person redaction, which must re-scan the GEDCOM
        file for spans to strip: with no sources to scan, ``private_spans()``
        is trivially empty, which looks identical to "no living people
        found" -- see :meth:`pack`.

        :param wipe: Clear existing data before writing.
        :return: :class:`~kg_utils.specs.BuildStats`.
        """
        if self.sources:
            save_sources(self.repo_root, self.sources)
        return super().build(wipe=wipe)

    def build_graph(self, *, wipe: bool = False) -> BuildStats:
        """Extract and write the graph, wiping it first if privacy needs that.

        ``wipe=False`` upserts over the existing graph and deletes nothing,
        so whatever an earlier build wrote about a person this build treats
        as living -- event nodes, ``HAS_EVENT`` edges, a marriage event,
        vectors -- would survive it. The build is done in full instead, and
        says so on stderr, in two cases: the privacy settings differ from the
        ones the store records (or it records none), or the store holds such
        a person, or the marriage of one, unredacted
        (:meth:`unredacted_living`), which an edited GEDCOM can cause under
        unchanged settings.

        :param wipe: Clear existing data before writing.
        :return: :class:`~kg_utils.specs.BuildStats`.
        """
        if not wipe and self.db_path.exists():
            extractor = self.make_extractor()
            reason = None
            if self._recorded_privacy() != _privacy_settings(extractor):
                reason = "the store does not record the current privacy settings"
            elif self.unredacted_living(extractor):
                reason = "the store holds people this build treats as living"
            if reason:
                print(
                    f"genkg: {reason}; doing a full rebuild instead of keeping the existing graph.",
                    file=sys.stderr,
                )
                wipe = True
        return super().build_graph(wipe=wipe)

    def _post_build_hook(self, store: GraphStore) -> None:
        """Record the privacy settings this build ran with, for :meth:`build_graph`.

        :param store: The store just written to.
        """
        store.con.execute(_BUILD_TABLE_SQL)
        store.con.execute(
            "INSERT OR REPLACE INTO genealogy_build (key, value) VALUES ('privacy', ?)",
            (_privacy_settings(self.make_extractor()),),
        )
        store.con.commit()

    def _recorded_privacy(self) -> str | None:
        """Return the privacy settings the store's last build recorded.

        :return: The recorded :func:`_privacy_settings`, or ``None`` for a
            store built before they were recorded.
        """
        con = self.store.con
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'genealogy_build'").fetchone():
            return None
        row = con.execute("SELECT value FROM genealogy_build WHERE key = 'privacy'").fetchone()
        return row[0] if row else None

    def strictest_extractor(self, extractor: GedcomExtractor) -> GedcomExtractor:
        """Return *extractor*, made no looser than the store it reads beside.

        The graph is redacted under the settings its build ran with. A later
        instance resolves its own, so a cutoff passed only to the build, or
        lowered since, would leave quoted GEDCOM lines showing people the
        graph withholds.

        :param extractor: An extractor under the caller's own settings.
        :return: An extractor with the longer cutoff of the two, that redacts
            unknown births if either does with redaction on.
        """
        recorded = json.loads(self._recorded_privacy() or "{}")
        settings = [
            (years, policy)
            for years, policy in (
                (extractor.living_cutoff_years, extractor.unknown_birth_policy),
                (recorded.get("living_cutoff_years"), recorded.get("unknown_birth_policy")),
            )
            if years is not None
        ]
        if not settings:
            return extractor
        return GedcomExtractor(
            extractor.repo_path,
            sources=extractor.sources,
            living_cutoff_years=max(years for years, _ in settings),
            unknown_birth_policy="redact" if ("redact" in {p for _, p in settings}) else "keep",
        )

    def unredacted_living(self, extractor: GedcomExtractor) -> list[str]:
        """Return the stored nodes that hold what *extractor* withholds about the living.

        :param extractor: The extractor whose privacy settings decide who is
            living.
        :return: The node id of every person *extractor* treats as living
            that the store holds under anything but the bare ``Living``
            placeholder, and of every family with a living spouse that the
            store holds with a marriage event.
        """
        unredacted: list[str] = []
        for source in extractor.sources:
            with GedcomFile(extractor.repo_path / source) as gedcom:
                for ind in gedcom.records("INDI"):
                    if not extractor.is_living(ind):
                        continue
                    node_id = f"person:{_xref(ind)}"
                    node = self.store.node(node_id)
                    if node is not None and (
                        node["name"] != LIVING_NAME
                        or self.store.edges_from(node_id, rel="HAS_EVENT")
                    ):
                        unredacted.append(node_id)
                for fam in gedcom.records("FAM"):
                    node_id = f"family:{_xref(fam)}"
                    if extractor.has_living_spouse(fam) and self.store.edges_from(
                        node_id, rel="HAS_EVENT"
                    ):
                        unredacted.append(node_id)
        return unredacted

    def make_extractor(self) -> GedcomExtractor:
        """Return the GEDCOM extractor for the configured sources.

        :return: A :class:`~genealogy_kg.extractor.GedcomExtractor`.
        """
        sources = self.sources if self.sources is not None else load_sources(self.repo_root)
        cutoff = self.living_cutoff_years
        if cutoff is None:
            cutoff = load_living_cutoff(self.repo_root)
        policy = self.unknown_birth_policy
        if policy is None:
            policy = load_unknown_birth_policy(self.repo_root)
        return GedcomExtractor(
            self.repo_root,
            sources=sources,
            living_cutoff_years=cutoff or None,
            unknown_birth_policy=policy,
        )

    def kind(self) -> str:
        """Return the KG kind string.

        :return: ``"genealogy"``.
        """
        return "genealogy"

    def index_meta_columns(self) -> tuple[str, ...]:
        """Vector metadata columns; adds ``text`` so hits surface their summary.

        :return: Column names.
        """
        return ("kind", "name", "qualname", "module_path", "text")

    def query(
        self,
        q: str,
        *,
        k: int = 8,
        hop: int = 1,
        rels: tuple[str, ...] = DEFAULT_GENEALOGY_RELS,
        **kwargs: Any,
    ) -> QueryResult:
        """Hybrid query, defaulting expansion to the genealogy edge set.

        :param q: Natural-language query. Must be non-empty and at most
            :data:`~genealogy_kg.validation.MAX_QUERY_LEN` characters.
        :param k: Top-K semantic hits, ``1``-:data:`~genealogy_kg.validation.MAX_K`.
        :param hop: Graph expansion hops, ``0``-:data:`~genealogy_kg.validation.MAX_HOP`.
        :param rels: Edge types to follow; defaults to every relation except
            ``CITES``.
        :return: :class:`~kg_utils.specs.QueryResult`.
        :raises ValueError: If ``q``, ``k``, or ``hop`` is out of bounds.
        """
        return super().query(q, k=k, hop=hop, rels=rels, **kwargs)

    def pack(
        self,
        q: str,
        *,
        k: int = 8,
        hop: int = 1,
        rels: tuple[str, ...] = DEFAULT_GENEALOGY_RELS,
        max_nodes: int | None = None,
        **kwargs: Any,
    ) -> SnippetPack:
        """Hybrid query + source-grounded GEDCOM snippet extraction.

        :param q: Natural-language query. Must be non-empty and at most
            :data:`~genealogy_kg.validation.MAX_QUERY_LEN` characters.
        :param k: Top-K semantic hits, ``1``-:data:`~genealogy_kg.validation.MAX_K`.
        :param hop: Graph expansion hops, ``0``-:data:`~genealogy_kg.validation.MAX_HOP`.
        :param rels: Edge types to follow; defaults to every relation except
            ``CITES``.
        :param max_nodes: Maximum nodes in the pack, ``1``-
            :data:`~genealogy_kg.validation.MAX_MAX_NODES`. ``None`` uses the
            SDK default.
        :return: :class:`~kg_utils.specs.SnippetPack`. No returned snippet
            contains a line from a submitter record, or, when living-person
            redaction is on, from a redacted person's real GEDCOM record, the
            record of a family with a living spouse, or a line that names a
            living person -- see :func:`_redact_snippet_overlaps`. The
            store's own privacy settings hold here too, where they are
            stricter -- see :meth:`strictest_extractor`.
        :raises ValueError: If ``q``, ``k``, ``hop``, or ``max_nodes`` is out
            of bounds.
        :raises RuntimeError: If living-person redaction is on but no
            GEDCOM sources resolved to verify it against -- see below.
        """
        if max_nodes is not None:
            kwargs["max_nodes"] = max_nodes
        result = super().pack(q, k=k, hop=hop, rels=rels, **kwargs)
        extractor = self.strictest_extractor(self.make_extractor())
        if extractor.living_cutoff_years is not None and not extractor.sources:
            # private_spans() re-scans the GEDCOM file for spans to strip; with
            # no sources resolved it is trivially empty -- indistinguishable
            # from "no living people found" if we just fell through. That
            # would silently serve unredacted records the moment a store's
            # config.json goes missing (see build()'s docstring). Fail loud
            # instead: this is the boundary the privacy filter depends on.
            raise RuntimeError(
                f"living-person redaction is on (living_cutoff_years="
                f"{extractor.living_cutoff_years}) but no GEDCOM sources "
                "resolved -- refusing to pack() without being able to verify "
                "redaction. Pass sources explicitly, or run 'genkg build "
                "--source ...' (or set [tool.genealogykg] sources in "
                "pyproject.toml) so this repo's sources can be found."
            )
        private_spans = extractor.private_spans()
        if not private_spans:
            return result
        return _redact_snippet_overlaps(result, private_spans)

    def analysis(self) -> dict[str, Any]:
        """Return the analysis data: counts, generation depth, surnames, hygiene lists.

        :return: See :func:`genealogy_kg.analysis.analyze_graph`.
        """
        return analyze_graph(self.store)

    def analyze(self) -> str:
        """Return a Markdown analysis report. Must not raise.

        :return: Markdown text.
        """
        try:
            return render_report(self.analysis(), self.stats())
        except Exception as exc:  # noqa: BLE001 - analyze() must not raise
            return f"# GenealogyKG Analysis\n\nAnalysis failed: {exc}\n"

    def person(self, xref: str) -> dict[str, Any] | None:
        """Return the person node for a GEDCOM xref such as ``I7``.

        :param xref: Individual xref -- ``I7``, ``@I7@``, or ``person:I7``.
        :return: Node dict, or ``None`` when absent.
        :raises ValueError: If ``xref`` is not a plausible GEDCOM pointer.
        """
        return self.node(f"person:{normalize_xref(xref)}")

    def tree(
        self, xref: str, *, direction: str = "descendants", generations: int = 4
    ) -> FamilyTree:
        """Render an ASCII family tree rooted at a person.

        :param xref: Individual xref -- ``I7``, ``@I7@``, or ``person:I7``.
        :param direction: ``"descendants"`` (default) or ``"ancestors"``.
        :param generations: Maximum generations to walk, ``1``-
            :data:`~genealogy_kg.validation.MAX_GENERATIONS`.
        :return: A :class:`~genealogy_kg.lineage.FamilyTree`.
        :raises ValueError: If ``xref`` or ``generations`` is invalid.
        """
        xref = normalize_xref(xref)
        bounded_int("generations", generations, 1, MAX_GENERATIONS)
        return ascii_tree(
            self.store, f"person:{xref}", direction=direction, generations=generations
        )

    def ancestors(self, xref: str, *, generations: int = 4) -> list[dict[str, Any]]:
        """Return the ancestors of a person, nearest generation first.

        :param xref: Individual xref -- ``I7``, ``@I7@``, or ``person:I7``.
        :param generations: Maximum generations to climb, ``1``-
            :data:`~genealogy_kg.validation.MAX_GENERATIONS`.
        :return: List of person node dicts, each with a ``generation`` key.
        :raises ValueError: If ``xref`` or ``generations`` is invalid.
        """
        xref = normalize_xref(xref)
        bounded_int("generations", generations, 1, MAX_GENERATIONS)
        return _walk_ancestors(self.store, f"person:{xref}", generations=generations)

    def descendants(self, xref: str, *, generations: int = 4) -> list[dict[str, Any]]:
        """Return the descendants of a person, nearest generation first.

        :param xref: Individual xref -- ``I7``, ``@I7@``, or ``person:I7``.
        :param generations: Maximum generations to descend, ``1``-
            :data:`~genealogy_kg.validation.MAX_GENERATIONS`.
        :return: List of person node dicts, each with a ``generation`` key.
        :raises ValueError: If ``xref`` or ``generations`` is invalid.
        """
        xref = normalize_xref(xref)
        bounded_int("generations", generations, 1, MAX_GENERATIONS)
        return _walk_descendants(self.store, f"person:{xref}", generations=generations)


__all__ = ["GenealogyKG", "DEFAULT_GENEALOGY_RELS"]
