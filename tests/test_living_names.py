"""Living-person privacy: the ways text can name someone, and where it can sit.

Every person, place and note here is invented.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genealogy_kg.export import PrivacySettings, export_web
from genealogy_kg.extractor import GedcomExtractor
from genealogy_kg.module import GenealogyKG

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n2 FORM LINEAGE-LINKED\n1 CHAR UTF-8\n"

#: I1 is long dead. I2 is living: given names, a nickname, a recorded married
#: name (Tolliver), and a husband whose surname (Ashgrove) no record gives her.
FAMILY = """\
0 @I1@ INDI
1 NAME Barnaby /Ancestor/
1 BIRT
2 DATE 1850
1 DEAT
2 DATE 1900
{fact}
1 FAMS @F1@
0 @I2@ INDI
1 NAME Marguerite Anne /Vossbrinck/
2 NICK Peggy
1 NAME Marguerite /Tolliver/
2 TYPE married
1 BIRT
2 DATE 3 MAR 1985
1 FAMC @F1@
1 FAMS @F2@
0 @I3@ INDI
1 NAME Lucius /Ashgrove/
1 BIRT
2 DATE 1980
1 FAMS @F2@
0 @F1@ FAM
1 HUSB @I1@
1 CHIL @I2@
0 @F2@ FAM
1 HUSB @I3@
1 WIFE @I2@
0 @S1@ SOUR
1 TITL {title}
0 TRLR
"""

MARKER = "zanzibar"

#: Ways a note can name I2.
NAMES = (
    "Marguerite Anne Vossbrinck",
    "Vossbrinck, Marguerite Anne",
    "Marguerite Vossbrinck",
    "vossbrinck, marguerite",
    "Marguerite A. Vossbrinck",
    "Marguerite A Vossbrinck",
    "Peggy Vossbrinck",
    'Marguerite "Peggy" Vossbrinck',
    "Marguerite /Vossbrinck/",
    "Marguerite Tolliver",
    "Marguerite Anne Tolliver",
    "Peggy Tolliver",
    "Marguerite Ashgrove",
)

#: Fields other than a note that can hold a name.
FIELDS = {
    "occupation": f"1 OCCU Nurse to Peggy Vossbrinck {MARKER}",
    "place": f"1 RESI\n2 PLAC Home of Peggy Vossbrinck {MARKER}, Ohio, USA",
    "birth place": f"1 BAPM\n2 PLAC Home of Peggy Vossbrinck {MARKER}, Ohio, USA",
    "date phrase": f"1 RESI\n2 DATE (when Peggy Vossbrinck {MARKER} came)",
    "event type": f"1 EVEN\n2 TYPE Lived with Peggy Vossbrinck {MARKER}",
    "address": f"1 RESI\n2 ADDR c/o Peggy Vossbrinck\n3 CONT {MARKER} Lane",
    "citation text": f"1 RESI\n2 SOUR @S1@\n3 DATA\n4 TEXT Told by Peggy Vossbrinck {MARKER}",
    "citation page": f"1 RESI\n2 SOUR @S1@\n3 PAGE Peggy Vossbrinck {MARKER}",
    "custom tag": f"1 _MEMO Ask Peggy Vossbrinck {MARKER}",
}


def _build(
    root: Path, fact: str, title: str = "Parish register", **settings: object
) -> GenealogyKG:
    """Build the family with *fact* on the dead man's record, and open it."""
    (root / "f.ged").write_text(HEAD + FAMILY.format(fact=fact, title=title))
    kg = GenealogyKG(root, sources=[Path("f.ged")], **settings)  # type: ignore[arg-type]
    kg.build(wipe=True)
    return kg


def _everything(kg: GenealogyKG) -> str:
    """All stored node text, and packs that quote every record."""
    rows = kg.store.con.execute("SELECT name, qualname, docstring, metadata FROM nodes")
    text = [str(value) for row in rows for value in row if value]
    text += [
        kg.pack(q, k=20, hop=2, max_nodes=60, context=context).to_markdown()
        for q in ("Barnaby Ancestor", "Parish register source")
        for context in (0, 30)
    ]
    return "\n".join(text)


def _stored(root: Path) -> bytes:
    """Every byte of the store a build wrote: nodes, edges, vectors and settings."""
    files = [f for f in (root / ".genealogykg").rglob("*") if f.is_file()]
    assert files
    return b"".join(f.read_bytes() for f in files)


def _names(root: Path, ged: str) -> GedcomExtractor:
    (root / "n.ged").write_text(HEAD + ged + "0 TRLR\n")
    return GedcomExtractor(root, sources=[Path("n.ged")], living_cutoff_years=100)


def _person(xref: str, name: str, born: int, *, died: int | None = None) -> str:
    death = f"1 DEAT\n2 DATE {died}\n" if died else ""
    return f"0 @{xref}@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE {born}\n{death}"


# ---------------------------------------------------------------------------
# The names that count
# ---------------------------------------------------------------------------


def test_every_form_of_a_living_persons_name_is_found(tmp_path: Path) -> None:
    (tmp_path / "f.ged").write_text(HEAD + FAMILY.format(fact="1 SEX M", title="T"))
    extractor = GedcomExtractor(tmp_path, sources=[Path("f.ged")], living_cutoff_years=100)
    missed = [n for n in NAMES if not extractor.names_living_person(f"Visited by {n} in May.")]
    assert missed == []


@pytest.mark.parametrize("text", ["Marguerite", "Peggy", "Miss Vossbrinck", "the Ancestor farm"])
def test_one_name_alone_does_not_count(tmp_path: Path, text: str) -> None:
    (tmp_path / "f.ged").write_text(HEAD + FAMILY.format(fact="1 SEX M", title="T"))
    extractor = GedcomExtractor(tmp_path, sources=[Path("f.ged")], living_cutoff_years=100)
    assert not extractor.names_living_person(f"Visited by {text} in May.")


def test_an_ancestors_name_is_not_taken_for_a_living_persons(tmp_path: Path) -> None:
    extractor = _names(
        tmp_path,
        _person("I1", "John Quincy /Harrow/", 1990)
        + _person("I2", "John Fitzgerald /Harrow/", 1800, died=1870)
        + _person("I3", "Anne /Harrow/", 1810, died=1880)
        + _person("I4", "Anne Louise /Harrow/", 1995)
        + _person("I5", "Rose Ellen /Harrow/", 1991)
        + _person("I6", "Mary Rose /Harrow/", 1820, died=1890)
        + _person("I7", "Peter Alan /James/", 1992)
        + _person("I8", "Peter James /Quill/", 1830, died=1899),
    )
    ancestors = ("John Harrow", "John Fitzgerald Harrow", "Anne Harrow", "Mary Rose Harrow")
    for ancestor in (*ancestors, "Peter James Quill"):
        assert not extractor.names_living_person(ancestor), ancestor
    for living in ("John Quincy Harrow", "John Q. Harrow", "Anne Louise Harrow"):
        assert extractor.names_living_person(living), living


def test_a_full_name_still_counts_when_an_ancestor_had_a_longer_one(tmp_path: Path) -> None:
    extractor = _names(
        tmp_path,
        _person("I1", "Mary /Harrow/", 1990) + _person("I2", "Mary Anne /Harrow/", 1800, died=1870),
    )
    assert extractor.names_living_person("Given by Mary Harrow.")
    assert not extractor.names_living_person("Given by Mary Anne Harrow.")


def test_a_title_or_an_initial_is_not_a_first_name(tmp_path: Path) -> None:
    extractor = _names(
        tmp_path,
        _person("I1", "Dr. Silas /Harrow/", 1990) + _person("I2", "J. Robert /Pell/", 1991),
    )
    assert extractor.names_living_person("Silas Harrow")
    assert not extractor.names_living_person("Dr. Harrow")
    assert not extractor.names_living_person("J. Pell")


def test_a_living_person_recorded_by_one_name_hides_notes_only(tmp_path: Path) -> None:
    """Someone recorded only as Boston must not take the city out of every place."""
    ged = (
        _person("I1", "Boston", 1990)
        + _person("I2", "Silas /Harrow/", 1800, died=1870).rstrip("\n")
        + "\n2 PLAC Boston, Massachusetts\n1 OCCU Boston printer\n1 NOTE Uncle of Boston.\n"
    )
    extractor = _names(tmp_path, ged)
    dead = next(s for s in extractor.extract() if getattr(s, "node_id", "") == "person:I2")
    assert "Boston, Massachusetts" in dead.docstring
    assert "Boston printer" in dead.docstring
    assert "Uncle" not in dead.docstring
    assert len(extractor.private_spans()["n.ged"]) == 2  # I1's record, I2's note


# ---------------------------------------------------------------------------
# The fields that are scanned
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", FIELDS)
def test_no_field_that_names_a_living_person_is_shown(tmp_path: Path, field: str) -> None:
    with _build(tmp_path, FIELDS[field]) as kg:
        text = _everything(kg)
    assert "Barnaby" in text
    for private in (MARKER, "Vossbrinck", "Peggy"):
        assert private not in text
        assert private.encode() not in _stored(tmp_path)


def test_a_source_title_that_names_a_living_person_is_withheld(tmp_path: Path) -> None:
    with _build(tmp_path, "1 SOUR @S1@", title=f"Letters of Peggy Vossbrinck {MARKER}") as kg:
        source = kg.node("source:S1")
        text = _everything(kg)
    assert source is not None and source["name"] == "S1"
    assert MARKER not in text and "Vossbrinck" not in text


def test_fields_that_name_nobody_living_are_kept(tmp_path: Path) -> None:
    with _build(tmp_path, "1 OCCU Clockmaker\n1 RESI\n2 PLAC Leeds, England") as kg:
        text = _everything(kg)
    for kept in (
        "Occupation: Clockmaker",
        "Leeds, England",
        "1 OCCU Clockmaker",
        "Parish register",
    ):
        assert kept in text


def test_the_web_export_leaves_out_a_partial_name(tmp_path: Path) -> None:
    fact = f"1 NOTE Visited by Marguerite Vossbrinck {MARKER}\n1 OCCU Nurse to Peggy Tolliver"
    with _build(tmp_path, fact) as kg:
        export_web(kg, tmp_path / "out", privacy=PrivacySettings(100))
    written = "".join(p.read_text() for p in (tmp_path / "out").rglob("*.json"))
    for private in (MARKER, "Marguerite", "Peggy", "Tolliver"):
        assert private not in written


def test_a_clipped_record_carries_the_number_of_each_line(tmp_path: Path) -> None:
    fact = "1 NOTE Visited by Marguerite Vossbrinck\n2 CONT in May.\n1 OCCU Clockmaker"
    with _build(tmp_path, fact) as kg:
        export_web(kg, tmp_path / "out", privacy=PrivacySettings(100))
    record = json.loads((tmp_path / "out" / "people" / "I1.json").read_text())["record"]
    source = (tmp_path / "f.ged").read_text().splitlines()
    assert len(record["lines"]) == len(record["numbers"]) == record["end"] - record["start"] - 1
    assert [source[n - 1] for n in record["numbers"]] == record["lines"]


def test_a_record_shown_whole_carries_no_line_numbers(tmp_path: Path) -> None:
    with _build(tmp_path, "1 OCCU Clockmaker") as kg:
        export_web(kg, tmp_path / "out", privacy=PrivacySettings(100))
    record = json.loads((tmp_path / "out" / "people" / "I1.json").read_text())["record"]
    assert "numbers" not in record


# ---------------------------------------------------------------------------
# The cutoff a store was built with
# ---------------------------------------------------------------------------

OLD = (
    HEAD
    + _person("I1", "Old /Neighbor/", 1800, died=1870)
    + "1 NOTE Remembered by Quentin Farrowby.\n"
    + _person("I2", "Quentin /Farrowby/", 1910)
    + "0 TRLR\n"
)


@pytest.mark.parametrize("later", [None, 5, 0])
def test_pack_keeps_the_cutoff_the_store_was_built_with(tmp_path: Path, later: int | None) -> None:
    (tmp_path / "f.ged").write_text(OLD)
    with GenealogyKG(tmp_path, sources=[Path("f.ged")], living_cutoff_years=150) as kg:
        kg.build(wipe=True)
    with GenealogyKG(tmp_path, living_cutoff_years=later) as kg:
        md = kg.pack("Neighbor", k=5, context=20).to_markdown()
    assert "Neighbor" in md
    assert "Farrowby" not in md


def test_pack_applies_a_cutoff_stricter_than_the_stores(tmp_path: Path) -> None:
    (tmp_path / "f.ged").write_text(OLD)
    with GenealogyKG(tmp_path, sources=[Path("f.ged")], living_cutoff_years=5) as kg:
        kg.build(wipe=True)
    with GenealogyKG(tmp_path, living_cutoff_years=150) as kg:
        assert "Farrowby" not in kg.pack("Neighbor", k=5, context=20).to_markdown()


def test_an_export_keeps_the_cutoff_the_store_was_built_with(tmp_path: Path) -> None:
    (tmp_path / "f.ged").write_text(OLD)
    with GenealogyKG(tmp_path, sources=[Path("f.ged")], living_cutoff_years=150) as kg:
        kg.build(wipe=True)
        export_web(kg, tmp_path / "out", privacy=PrivacySettings(100))
    written = "".join(p.read_text() for p in (tmp_path / "out").rglob("*.json"))
    assert "Neighbor" in written and "Farrowby" not in written


def test_no_wipe_rebuilds_a_store_made_under_the_old_name_rules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with _build(tmp_path, "1 OCCU Clockmaker") as kg:
        kg.store.con.execute(
            "UPDATE genealogy_build SET value = ? WHERE key = 'privacy'",
            ('{"living_cutoff_years": 100, "unknown_birth_policy": "redact"}',),
        )
        kg.store.con.commit()
        capsys.readouterr()
        kg.build(wipe=False)
    assert "full rebuild" in capsys.readouterr().err
