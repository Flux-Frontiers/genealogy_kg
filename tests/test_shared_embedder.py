"""GenealogyKG uses the embedder it is given and loads no model of its own (fleet item 129)."""

from __future__ import annotations

from pathlib import Path

import pytest
from kg_utils.contract import check_embedder
from kg_utils.embedder import Embedder
from kg_utils.testing import HashEmbedder

from genealogy_kg.module import GenealogyKG


def test_query_embeds_with_the_embedder_it_is_given(
    corpus_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One caller, one model: kg-rag hands every KG the embedder it already holds."""

    def reopen(embedder: Embedder | None = None) -> GenealogyKG:
        return GenealogyKG(corpus_root, sources=[Path("family.ged")], embedder=embedder)

    built = reopen(HashEmbedder())
    built.build(wipe=True)
    built.close()

    def refuse(*_args, **_kwargs):
        raise AssertionError("GenealogyKG loaded a model of its own")

    monkeypatch.setattr("kg_utils.pipeline.SentenceTransformerEmbedder", refuse)

    # Without an embedder the KG loads its own, so the refusal above is a real check.
    with pytest.raises(AssertionError, match="loaded a model of its own"):
        reopen().query("married in Boston", k=3)

    assert check_embedder(reopen, HashEmbedder(), "married in Boston") == []
    assert reopen(HashEmbedder()).query("married in Boston", k=3).nodes
