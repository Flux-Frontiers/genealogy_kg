"""Living-person privacy beyond a person's own record: a living couple's
``FAM`` record, notes that name a living person, and ``build(wipe=False)``
after the settings get stricter.

Every person, place and note in ``FAMILY_GED`` is invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from kg_utils.specs import SnippetPack

from genealogy_kg.extractor import GedcomExtractor, name_pattern
from genealogy_kg.module import GenealogyKG

#: Under a 100-year cutoff I4, I5 and I6 are living; under 5 years nobody is.
#: F2 has one living spouse, F3 two. F3 sits between F1 and S1 so the context
#: padding of both neighbors reaches into it.
FAMILY_GED = """\
0 HEAD
1 GEDC
2 VERS 5.5.1
2 FORM LINEAGE-LINKED
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Oswin /Thackeray/
1 SEX M
1 BIRT
2 DATE 1901
2 PLAC Whitby, Yorkshire, England
2 NOTE Entry copied out by Zelda Quillfeather.
1 DEAT
2 DATE 1980
1 OCCU Clockmaker
1 FAMS @F1@
1 NOTE Kept a workshop on Flowergate until 1960.
0 @I2@ INDI
1 NAME Hester /Marlowe/
1 SEX F
1 BIRT
2 DATE 1905
1 DEAT
2 DATE 1985
1 FAMS @F1@
1 NOTE Godmother to Zelda
2 CONC  Quillfeather, who was born in Leeds
2 CONT and now keeps the Flowergate letters.
0 @I3@ INDI
1 NAME Edmund /Thackeray/
1 SEX M
1 BIRT
2 DATE 1930
1 DEAT
2 DATE 2001
1 FAMC @F1@
1 FAMS @F2@
1 NOTE @N1@
0 @I4@ INDI
1 NAME Zelda /Quillfeather/
1 SEX F
1 BIRT
2 DATE 12 MAY 1990
2 PLAC Leeds, Yorkshire, England
1 OCCU Cartographer
1 FAMS @F3@
0 @I5@ INDI
1 NAME Corwin /Thackeray/
1 SEX M
1 BIRT
2 DATE 1988
1 FAMC @F2@
1 FAMS @F3@
0 @I6@ INDI
1 NAME Ottilie /Brackenridge/
1 SEX F
1 BIRT
2 DATE 1960
1 FAMS @F2@
0 @N1@ NOTE His papers passed to Zelda Quillfeather
1 CONT in 2001.
0 @F2@ FAM
1 HUSB @I3@
1 WIFE @I6@
1 CHIL @I5@
1 MARR
2 DATE 4 APR 1987
2 PLAC Harrogate, Yorkshire, England
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 1928
2 PLAC Whitby, Yorkshire, England
1 NOTE Their family bible is held by Zelda Quillfeather.
0 @F3@ FAM
1 HUSB @I5@
1 WIFE @I4@
1 MARR
2 DATE 9 SEP 2015
2 PLAC Scarborough, Yorkshire, England
0 @S1@ SOUR
1 TITL Whitby parish register (fictional)
1 NOTE Transcribed in 2019 by Zelda Quillfeather.
0 TRLR
"""

QUERIES = ("Thackeray family marriage", "Thackeray Marlowe clockmaker parish register")

#: Lines of padding around each record: none, the default, and enough for one
#: window to run across several records.
CONTEXTS = (0, 5, 30)


def _kg(
    tmp_path: Path, *, cutoff: int = 100, wipe: bool = True, ged: str = FAMILY_GED
) -> GenealogyKG:
    """Build *ged* in *tmp_path* and return the open KG."""
    (tmp_path / "family.ged").write_text(ged)
    kg = GenealogyKG(repo_root=tmp_path, sources=[Path("family.ged")], living_cutoff_years=cutoff)
    kg.build(wipe=wipe)
    return kg


def _packs(kg: GenealogyKG) -> list[tuple[int, SnippetPack]]:
    """One pack per query and padding, wide enough to pull in the whole graph."""
    return [
        (context, kg.pack(q, k=20, hop=2, max_nodes=60, context=context))
        for q in QUERIES
        for context in CONTEXTS
    ]


def _windows(pack: SnippetPack) -> list[tuple[int, int]]:
    """The line window of every snippet in *pack*, before clipping."""
    return [(n["snippet"]["start"], n["snippet"]["end"]) for n in pack.nodes if n.get("snippet")]


def _record_lines(xref: str) -> set[int]:
    """The 1-based lines of one level-0 record in ``FAMILY_GED``."""
    lines = FAMILY_GED.splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith(f"0 @{xref}@"))
    last = next(i for i in range(first + 1, len(lines)) if lines[i].startswith("0 "))
    return set(range(first + 1, last + 1))


def _lines_containing(*needles: str) -> set[int]:
    """The 1-based lines of ``FAMILY_GED`` that contain any of *needles*."""
    return {
        i
        for i, line in enumerate(FAMILY_GED.splitlines(), start=1)
        if any(needle in line for needle in needles)
    }


def _indexed_ids(kg: GenealogyKG) -> set[str]:
    """The id of every row in the vector index."""
    return kg.index._get_backend().existing_ids()


def _all_node_text(kg: GenealogyKG) -> str:
    """Every stored name, qualname, docstring and metadata blob, joined."""
    rows = kg.store.con.execute("SELECT id, name, qualname, docstring, metadata FROM nodes")
    return "\n".join(str(value) for row in rows for value in row if value)


# ---------------------------------------------------------------------------
# What pack() must never show
# ---------------------------------------------------------------------------


def test_private_spans_cover_living_families_and_notes_naming_the_living(tmp_path: Path) -> None:
    kg = _kg(tmp_path)
    spans = kg.make_extractor().private_spans()["family.ged"]
    private = {line for lo, hi in spans.values() for line in range(lo, hi + 1)}

    expected = set().union(*(_record_lines(x) for x in ("I4", "I5", "I6", "N1", "F2", "F3")))
    expected |= _lines_containing(
        "Entry copied out by",  # an event's note
        "Godmother to Zelda",  # a person's note, with its two continuation lines
        "Quillfeather, who was born",
        "keeps the Flowergate letters",
        "family bible",  # a family's note
        "Transcribed in 2019",  # a source's note
    )
    assert private == expected


# ---------------------------------------------------------------------------
# A living couple's FAM record
# ---------------------------------------------------------------------------


def test_pack_clips_the_fam_record_of_a_living_couple(tmp_path: Path) -> None:
    kg = _kg(tmp_path)
    f3 = _record_lines("F3")
    reached = False
    for context, pack in _packs(kg):
        # F1 and S1 are not private, and their padded windows run into F3.
        reached |= context > 0 and any(
            f3 & set(range(start, end + 1)) for start, end in _windows(pack)
        )
        md = pack.to_markdown()
        for private in ("9 SEP 2015", "Scarborough", "4 APR 1987", "Harrogate"):
            assert private not in md, f"{private!r} with context={context}"
    assert reached, "no padded window reached the living couple's record"


def test_a_family_with_a_living_spouse_keeps_its_node_but_grounds_no_snippet(
    tmp_path: Path,
) -> None:
    kg = _kg(tmp_path)
    for xref in ("F2", "F3"):  # one living spouse, two living spouses
        family = kg.node(f"family:{xref}")
        assert family is not None
        assert family["lineno"] is None and family["end_lineno"] is None
        assert "Married" not in family["docstring"]
        assert kg.node(f"event:{xref}:MARR") is None
    f1 = kg.node("family:F1")
    assert f1 is not None and f1["lineno"] == min(_record_lines("F1"))
    assert "Married 1928" in f1["docstring"]

    # The marriage of two people who are not living is still quoted.
    packs = [pack.to_markdown() for context, pack in _packs(kg) if context == 0]
    assert any("2 DATE 1928" in md for md in packs)


# ---------------------------------------------------------------------------
# Notes that name a living person
# ---------------------------------------------------------------------------


def test_no_stored_node_carries_a_note_that_names_a_living_person(tmp_path: Path) -> None:
    kg = _kg(tmp_path)
    text = _all_node_text(kg)
    assert "Quillfeather" not in text
    assert "Zelda" not in text
    # The rest of a dropped note goes with the name.
    assert "born in Leeds" not in text
    assert "passed to" not in text
    # A note that names nobody living is kept.
    assert "Flowergate until 1960" in text


def test_query_and_node_lookups_drop_a_note_that_names_a_living_person(tmp_path: Path) -> None:
    kg = _kg(tmp_path)

    hester = kg.person("I2")
    assert hester is not None and hester["name"] == "Hester Marlowe"
    assert "Notes:" not in hester["docstring"]
    edmund = kg.person("I3")  # his note is a pointer to a shared NOTE record
    assert edmund is not None and "Notes:" not in edmund["docstring"]
    birth = kg.node("event:I1:BIRT")
    assert birth is not None and birth["docstring"] == "Birth 1901 in Whitby, Yorkshire, England"
    oswin = kg.person("I1")
    assert oswin is not None and "Notes: Kept a workshop on Flowergate" in oswin["docstring"]

    result = kg.query("Hester Marlowe godmother letters", k=20, hop=2).to_json()
    assert "Hester Marlowe" in result
    assert "Quillfeather" not in result
    assert "Zelda" not in result


def test_pack_clips_the_raw_lines_of_a_note_that_names_a_living_person(tmp_path: Path) -> None:
    kg = _kg(tmp_path)
    noted = _lines_containing("Godmother to Zelda", "family bible", "Transcribed in 2019")
    reached: set[int] = set()
    kept = ""
    for context, pack in _packs(kg):
        for start, end in _windows(pack):
            reached |= noted & set(range(start, end + 1))
        md = pack.to_markdown()
        kept += md
        assert "Quillfeather" not in md, f"context={context}"
        assert "Zelda" not in md, f"context={context}"
        # Continuation lines of a clipped note go with it, whether or not the
        # name is on them: person, pointer target, event, family, source.
        for rest in ("born in Leeds", "Flowergate letters", "in 2001.", "family bible"):
            assert rest not in md, f"{rest!r} with context={context}"
        assert "Transcribed in 2019" not in md, f"context={context}"
    assert reached == noted, "the packs must cover the person, family and source notes"
    # A note that names nobody living is still quoted, as is the record around
    # each clipped note.
    assert "1 NOTE Kept a workshop on Flowergate until 1960." in kept
    assert "1 NAME Hester /Marlowe/" in kept
    assert "1 TITL Whitby parish register (fictional)" in kept


def test_notes_and_marriages_are_kept_when_nobody_is_living(tmp_path: Path) -> None:
    kg = _kg(tmp_path, cutoff=5)
    assert kg.make_extractor().private_spans() == {}
    hester = kg.person("I2")
    assert hester is not None and "Godmother to Zelda Quillfeather" in hester["docstring"]
    kept = "".join(pack.to_markdown() for _, pack in _packs(kg))
    assert "1 NOTE Godmother to Zelda" in kept
    assert "2 DATE 9 SEP 2015" in kept


# ---------------------------------------------------------------------------
# build(wipe=False) after the settings get stricter
# ---------------------------------------------------------------------------


def test_no_wipe_build_after_a_stricter_cutoff_leaves_nothing_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    loose = _kg(tmp_path, cutoff=5)
    assert loose.node("event:I4:BIRT") is not None
    assert loose.node("event:F3:MARR") is not None
    assert "event:I4:OCCU" in _indexed_ids(loose)
    loose.close()
    capsys.readouterr()

    kg = _kg(tmp_path, cutoff=100, wipe=False)

    zelda = kg.person("I4")
    assert zelda is not None and zelda["name"] == "Living"
    stored = {row[0] for row in kg.store.con.execute("SELECT id FROM nodes")}
    indexed = _indexed_ids(kg)
    for ids in (stored, indexed):
        leftovers = sorted(
            i
            for i in ids
            if i.startswith(("event:I4:", "event:I5:", "event:I6:", "event:F2:", "event:F3:"))
        )
        assert leftovers == []
    assert kg.store.edges_from("person:I4", rel="HAS_EVENT") == []
    assert "Quillfeather" not in _all_node_text(kg)
    # People who are still not living keep their events.
    assert "event:I1:BIRT" in stored and "event:I1:BIRT" in indexed
    assert "does not record the current privacy settings" in capsys.readouterr().err


def test_no_wipe_build_with_unchanged_settings_keeps_the_existing_graph(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first = _kg(tmp_path)
    first.store.con.execute(
        "INSERT INTO nodes (id, kind, name) VALUES ('place:kept', 'place', 'Kept')"
    )
    first.store.con.commit()
    first.close()
    capsys.readouterr()

    kg = _kg(tmp_path, wipe=False)

    assert "full rebuild" not in capsys.readouterr().err
    assert kg.node("place:kept") is not None


def test_no_wipe_build_of_a_store_with_no_recorded_settings_rebuilds_in_full(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A store built before the settings were recorded.
    old = _kg(tmp_path)
    old.store.con.execute("DROP TABLE genealogy_build")
    old.store.con.execute("INSERT INTO nodes (id, kind, name) VALUES ('place:stale', 'place', 'S')")
    old.store.con.commit()
    old.close()
    capsys.readouterr()

    kg = _kg(tmp_path, wipe=False)

    assert "does not record the current privacy settings" in capsys.readouterr().err
    assert kg.node("place:stale") is None


def test_no_wipe_build_after_an_edit_makes_someone_living_leaves_nothing_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Under a 150-year cutoff Oswin (I1, born 1901) is living once his death
    # record is gone. The settings do not change; the GEDCOM does.
    before = _kg(tmp_path, cutoff=150)
    assert before.node("event:I1:OCCU") is not None
    before.close()
    capsys.readouterr()
    edited = FAMILY_GED.replace("1 DEAT\n2 DATE 1980\n", "")
    assert edited != FAMILY_GED

    kg = _kg(tmp_path, cutoff=150, wipe=False, ged=edited)

    assert "treats as living" in capsys.readouterr().err
    oswin = kg.person("I1")
    assert oswin is not None and oswin["name"] == "Living"
    leftovers = [i for i in _indexed_ids(kg) if i.startswith("event:I1:")]
    leftovers += [
        r[0] for r in kg.store.con.execute("SELECT id FROM nodes WHERE id LIKE 'event:I1:%'")
    ]
    assert leftovers == []
    assert "Oswin" not in _all_node_text(kg)


def test_no_wipe_build_after_a_family_gains_a_living_spouse_drops_its_marriage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # F1's wife becomes a person the store has never held, so no stored
    # person is unredacted; only the family's marriage event is left over.
    before = _kg(tmp_path)
    assert before.node("event:F1:MARR") is not None
    before.close()
    capsys.readouterr()
    edited = FAMILY_GED.replace(
        "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@", "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I9@"
    )
    edited = edited.replace(
        "0 @N1@ NOTE",
        "0 @I9@ INDI\n1 NAME Perpetua /Lindqvist/\n1 BIRT\n2 DATE 1995\n1 FAMS @F1@\n0 @N1@ NOTE",
    )
    edited = edited.replace("1 FAMS @F1@\n1 NOTE Godmother", "1 NOTE Godmother")  # Hester leaves F1
    assert edited.count("@I9@") == 2 and edited.count("1 FAMS @F1@") == 2

    kg = _kg(tmp_path, wipe=False, ged=edited)

    assert kg.node("event:F1:MARR") is None
    assert "event:F1:MARR" not in _indexed_ids(kg)
    assert "1928" not in _all_node_text(kg)
    assert "treats as living" in capsys.readouterr().err


def test_the_per_word_name_scan_agrees_with_one_pattern_over_every_name(tmp_path: Path) -> None:
    # names_living_person() scans a text only for the names it could hold.
    # That shortcut must never differ from name_pattern() over every name,
    # including where re.IGNORECASE and str.lower() part ways (dotless i).
    people = [("Zelda", "Quillfeather"), ("Corwin", "Thackeray"), ("Jean-Luc", "O'Brien")]
    people += [
        ("Zo\u00eb", "M\u00fcller"),
        ("\u0130pek", "Y\u0131ld\u0131z"),
        ("G\u00fcnther", "Stra\u00dfe"),
    ]
    records = [
        f"0 @I{i}@ INDI\n1 NAME {g} /{s}/\n1 BIRT\n2 DATE 1990" for i, (g, s) in enumerate(people)
    ]
    ged = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n" + "\n".join(records) + "\n0 TRLR\n"
    (tmp_path / "family.ged").write_text(ged, encoding="utf-8")
    extractor = GedcomExtractor(tmp_path, sources=[Path("family.ged")], living_cutoff_years=100)
    whole = name_pattern(extractor.living_names)

    texts = [
        "",
        "Zelda",
        "Quillfeathers",
        "a clockmaker of Whitby",
        "caf\u00e9 owner, friend of Corwin Thackeray",
    ]
    for given, surname in people:
        for form in (f"{given} {surname}", f"{surname}, {given}"):
            for variant in (form, form.upper(), form.lower(), form.title(), form.swapcase()):
                texts += [variant, f"seen with {variant} in town", f"x{variant}", f"{variant}s"]

    hits = [bool(whole.search(text)) for text in texts]
    assert any(hits) and not all(hits)
    for text, hit in zip(texts, hits, strict=True):
        assert extractor.names_living_person(text) == hit, text
