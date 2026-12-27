"""genealogy_kg/extractor.py

GedcomExtractor -- KGExtractor that turns a GEDCOM file into the graph model
described in docs/DESIGN.md: ``person``, ``family``, ``event``, ``place`` and
``source`` nodes; ``CHILD_IN``, ``SPOUSE_IN``, ``PARENT_OF``, ``MARRIED_TO``,
``HAS_EVENT``, ``OCCURRED_AT``, ``CITES`` and ``WITHIN`` edges.

Lineage edges (``CHILD_IN``, ``PARENT_OF``, ``SPOUSE_IN``, ``MARRIED_TO``)
are derived exactly once, from each ``FAM`` record's ``HUSB``/``WIFE``/
``CHIL`` list -- never re-derived from an individual's own ``FAMC``/``FAMS``
pointers, which describe the same relationships from the other side and
would just emit the same edges twice.

Extraction is deterministic: node ids derive from GEDCOM xrefs and tags, and
records are emitted in file order.

Living-person redaction (``living_cutoff_years``): a person with no death or
burial record whose birth (or baptism/christening) falls within that many
years of today is emitted as a bare ``person`` node named ``Living`` -- no
name, dates, events, notes or citations -- and their name is withheld from
every other node's prose too: a note, place, occupation, source title or other
value that names them is left out whole, and a family they are a spouse in
keeps its members but no marriage details and no line span. ``unknown_birth_policy="redact"`` also redacts
people with no usable birth date and no death/burial evidence. Off unless
configured here; ``GenealogyKG`` turns both on by default (see
:mod:`genealogy_kg.config`).

Author: Eric G. Suchanek, PhD
License: Elastic 2.0
"""

from __future__ import annotations

import re
from collections.abc import Generator, Iterable, Iterator
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any, Final

from ged4py.date import DateValueTypes
from kg_utils.extractor import KGExtractor
from kg_utils.specs import EdgeSpec, NodeSpec

from genealogy_kg.gedcom import EVENT_TAGS, GedcomFile, RecordSpan, place_slug
from genealogy_kg.temporal import iso_date, person_temporal_keys, temporal_keys

NODE_KINDS: tuple[str, ...] = ("person", "family", "event", "place", "source")
EDGE_KINDS: tuple[str, ...] = (
    "CHILD_IN",
    "SPOUSE_IN",
    "PARENT_OF",
    "MARRIED_TO",
    "HAS_EVENT",
    "OCCURRED_AT",
    "CITES",
    "WITHIN",
)

#: Name and qualname given to a redacted living person.
LIVING_NAME = "Living"

#: Level-0 records naming the file's submitter, never shown by ``pack()``.
SUBMITTER_TAGS: frozenset[str] = frozenset({"SUBM"})

_WORD_RE = re.compile(r"\w+")

#: Marks that can sit inside a written name: ``Zelda /Quill/``, ``Ann "Nan" Quill``.
_NAME_MARKS_RE = re.compile(r'[/"()\u201c\u201d]')

#: A nickname written inside the given names, in quotes or parentheses.
_NICKNAME_RE = re.compile(r'["(\u201c]([^"()\u201c\u201d]+)[")\u201d]')

#: Words that can open a given name without being one.
_HONORIFICS: frozenset[str] = frozenset(
    "mr mrs ms miss dr sir dame lord lady prince princess king queen rev".split()
)

#: Names shorter than this are not scanned for: a three-letter name matches
#: inside ordinary words and would refuse every export.
MIN_SCANNED_NAME: Final[int] = 4

_EVENT_LABELS: dict[str, str] = {
    "BIRT": "Birth",
    "DEAT": "Death",
    "BURI": "Burial",
    "BAPM": "Baptism",
    "CHR": "Christening",
    "MARR": "Marriage",
    "DIV": "Divorce",
    "RESI": "Residence",
    "OCCU": "Occupation",
    "IMMI": "Immigration",
    "EMIG": "Emigration",
    "CENS": "Census",
}
_SEX_WORDS = {"M": "male", "F": "female"}


def _xref(rec: Any) -> str:
    """Return a record's xref id without the ``@`` delimiters."""
    return (rec.xref_id or "").strip("@")


def _sex_word(sex: Any) -> str:
    """Render a GEDCOM ``SEX`` value as a word, e.g. ``"M"`` -> ``"male"``.

    :param sex: A GEDCOM ``SEX`` value, or falsy for unknown.
    :return: ``"male"``/``"female"``, the lowercased raw value for anything
        else, or ``""`` when ``sex`` is falsy.
    """
    if not sex:
        return ""
    s = str(sex).strip().upper()
    return _SEX_WORDS.get(s, str(sex).strip().lower())


def _first_event(rec: Any, tags: tuple[str, ...]) -> Any | None:
    """Return the first sub-record among ``tags`` that is present."""
    for tag in tags:
        ev = rec.sub_tag(tag)
        if ev is not None:
            return ev
    return None


def name_forms(ind: Any) -> list[str]:
    """Return the forms of a person's name that free text could contain.

    :param ind: A ged4py ``INDI`` record.
    :return: The formatted name, ``"Surname, Given"`` and ``"Given Surname"``,
        less any form shorter than :data:`MIN_SCANNED_NAME`.
    """
    full = ind.name.format()
    surname = ind.name.surname or ""
    given = ind.name.given or ""
    forms = {full, f"{surname}, {given}".strip(", "), f"{given} {surname}".strip()}
    return [f for f in forms if len(f) >= MIN_SCANNED_NAME]


def _fold_name(text: str) -> str:
    """Drop slashes, quotes and parentheses, and fold runs of whitespace."""
    return " ".join(_NAME_MARKS_RE.sub(" ", text).split())


def _name_parts(ind: Any) -> tuple[list[list[str]], list[str], list[str]]:
    """Split everything a person is recorded as being called into its parts.

    :param ind: A ged4py ``INDI`` record.
    :return: The given names of each ``NAME``, as words, less any honorific;
        the nicknames; and the surnames: each ``NAME``'s, a married name, and
        the surname of each husband of a wife.
    """
    givens: list[list[str]] = []
    nicknames: list[str] = []
    surnames: list[str] = []
    for rec in ind.sub_tags("NAME"):
        given = rec.value[0] or ""
        nicknames += _NICKNAME_RE.findall(given)
        words = _fold_name(_NICKNAME_RE.sub(" ", given)).split()
        while words and words[0].rstrip(".").casefold() in _HONORIFICS:
            words.pop(0)
        givens.append(words)
        surnames.append(rec.value[1] or "")
        nicknames += [n for r in rec.sub_tags("NICK") for n in str(r.value or "").split(",")]
        for tag in ("_MARNM", "_MARN"):
            for r in rec.sub_tags(tag):
                # Either the surname alone or the whole married name.
                married = _fold_name(str(r.value or ""))
                if words and married.casefold().startswith(words[0].casefold() + " "):
                    married = married.split()[-1]
                surnames.append(married)
    for fam in ind.sub_tags("FAMS") if ind.sex != "M" else ():
        husband = fam.sub_tag("HUSB")
        if husband is not None and _xref(husband) != _xref(ind):
            surnames.append(husband.name.surname or "")
    return (
        givens,
        list(dict.fromkeys(filter(None, map(_fold_name, nicknames)))),
        list(dict.fromkeys(filter(None, map(_fold_name, surnames)))),
    )


def short_name_forms(ind: Any) -> set[str]:
    """Return the less than full forms of a person's name that text could contain.

    Each pairs a surname, before or after, with a first name, a first name and
    middle initials, a nickname, or a first name and nickname; and each
    recorded surname with each recorded set of given names. A first name that
    is only an initial does not count.

    :param ind: A ged4py ``INDI`` record.
    :return: The forms, less any shorter than :data:`MIN_SCANNED_NAME`.
    """
    givens, nicknames, surnames = _name_parts(ind)
    called = set(nicknames)
    for words in filter(None, givens):
        called.add(" ".join(words))
        first, middle = words[0], words[1:]
        if len(first.rstrip(".")) < 2:
            continue
        called.add(first)
        called.update(f"{first} {nickname}" for nickname in nicknames)
        if middle:
            called.add(" ".join([first, *(f"{w[0]}." for w in middle)]))
            called.add(" ".join([first, *(w[0] for w in middle)]))
    forms = {f for c in called for s in surnames for f in (f"{c} {s}", f"{s}, {c}")}
    return {f for f in forms if len(f) >= MIN_SCANNED_NAME}


def _contained_name_forms(forms: Iterable[str]) -> set[str]:
    """Return every run of two or more words in *forms*, case folded.

    ``Mary Rose Harrow`` holds ``Rose Harrow``, and ``John Quincy Adams``
    holds ``John Quincy``: neither may be taken for a living person of that
    name.

    :param forms: Names of someone who is not living, whitespace folded.
    :return: The runs, each *form* itself included.
    """
    return {
        " ".join(words[i:j])
        for words in (form.casefold().split() for form in forms)
        for i in range(len(words) - 1)
        for j in range(i + 2, len(words) + 1)
    }


def name_pattern(names: Iterable[str]) -> re.Pattern[str]:
    """Compile the pattern that finds any of *names* as whole words, ignoring case.

    :param names: The names to find.
    :return: The pattern. With no names, it matches nothing.
    """
    alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    found = rf"(?<!\w)(?:{alternatives})(?!\w)" if alternatives else r"(?!)"
    return re.compile(found, re.IGNORECASE)


def place_hierarchy(place: str) -> list[str]:
    """Split a comma-separated ``PLAC`` string into its enclosing places.

    :param place: ``"Cincinnati, Hamilton, Ohio, USA"``.
    :return: ``["Cincinnati, Hamilton, Ohio, USA", "Hamilton, Ohio, USA",
        "Ohio, USA", "USA"]``; a string without commas gives a one-item list.
    """
    parts = [part.strip() for part in place.split(",")]
    parts = [part for part in parts if part]
    return [", ".join(parts[i:]) for i in range(len(parts))] or [place.strip()]


class GedcomExtractor(KGExtractor):
    """Extract nodes and edges from one or more GEDCOM files.

    :param repo_path: Repository root; source paths are stored relative to it.
    :param config: Optional configuration dict (unused; sources are explicit).
    :param sources: GEDCOM files to index, as paths relative to ``repo_path``.
    :param living_cutoff_years: Redact people without a death record born
        within this many years of today. ``None`` (the default) redacts nobody.
    :param unknown_birth_policy: How to handle people with no usable birth
        date and no death/burial evidence: ``"keep"`` (default) or ``"redact"``.
    """

    def __init__(
        self,
        repo_path: Path,
        config: dict[str, Any] | None = None,
        sources: list[Path] | None = None,
        *,
        living_cutoff_years: int | None = None,
        unknown_birth_policy: str = "keep",
    ) -> None:
        super().__init__(repo_path, config)
        if unknown_birth_policy not in {"keep", "redact"}:
            raise ValueError('unknown_birth_policy must be "keep" or "redact"')
        self.sources: list[Path] = list(sources) if sources else []
        self.living_cutoff_years = living_cutoff_years
        self.unknown_birth_policy = unknown_birth_policy
        self._living_after_year: int | None = (
            date.today().year - living_cutoff_years if living_cutoff_years is not None else None
        )

    # ------------------------------------------------------------------
    # Living-person redaction
    # ------------------------------------------------------------------

    def is_living(self, ind: Any) -> bool:
        """Return whether a person is redacted under ``living_cutoff_years``.

        :param ind: A ged4py ``INDI`` record.
        :return: ``True`` when redaction is on, the person has no ``DEAT`` or
            ``BURI`` record, and their birth year is after the cutoff or their
            birth date is unusable under the conservative policy.
        """
        if self._living_after_year is None:
            return False
        if _first_event(ind, ("DEAT", "BURI")) is not None:
            return False
        birth = _first_event(ind, ("BIRT", "BAPM", "CHR"))
        keys = temporal_keys(birth.sub_tag_value("DATE")) if birth is not None else {}
        born = keys.get("occurred_start") or keys.get("occurred_end")
        if born is None:
            return self.unknown_birth_policy == "redact"
        return int(born[:4]) > self._living_after_year

    def _name(self, ind: Any) -> str:
        """Return a person's formatted name, or ``LIVING_NAME`` when redacted."""
        return LIVING_NAME if self.is_living(ind) else ind.name.format()

    def has_living_spouse(self, fam: Any) -> bool:
        """Return whether a family's husband or wife is redacted as living.

        Such a family keeps its structure, but its record is private: the
        ``MARR`` date and place are facts about a living person.

        :param fam: A ged4py ``FAM`` record.
        :return: ``True`` when either spouse :meth:`is_living`.
        """
        return any(self.is_living(s) for s in (fam.sub_tag("HUSB"), fam.sub_tag("WIFE")) if s)

    @cached_property
    def living_names(self) -> dict[str, str]:
        """The real names of everyone redacted as living, across every source.

        A name someone not living also bears is left out: a living namesake
        of an ancestor cannot be told apart by name, and the ancestor's own
        record must carry it. A full name is left out only for someone whose
        full name is the same; a short form, for anyone it could mean.

        :return: Each :func:`name_forms` and :func:`short_name_forms` form
            mapped to its bearer's xref. Empty when redaction is off.
        """
        names: dict[str, str] = {}
        short: dict[str, str] = {}
        shared: set[str] = set()
        shared_short: set[str] = set()
        if self._living_after_year is None:
            return names
        for source in self.sources:
            with GedcomFile(self.repo_path / source) as gedcom:
                for ind in gedcom.records("INDI"):
                    full = {f for n in name_forms(ind) for f in (n, _fold_name(n))}
                    forms = short_name_forms(ind)
                    if self.is_living(ind):
                        names.update(dict.fromkeys(full, _xref(ind)))
                        short.update(dict.fromkeys(forms, _xref(ind)))
                    else:
                        shared.update(f.casefold() for f in full)
                        shared_short |= _contained_name_forms(full | forms)
        shared_short |= shared
        found = {n: xref for n, xref in short.items() if n.casefold() not in shared_short}
        found.update({n: xref for n, xref in names.items() if n.casefold() not in shared})
        return found

    @cached_property
    def _living_patterns(
        self,
    ) -> tuple[re.Pattern[str], re.Pattern[str], dict[str, re.Pattern[str]]]:
        """The patterns :meth:`names_living_person` scans with.

        :return: :func:`name_pattern` over every one of :attr:`living_names`;
            over the names that are not ASCII; and, per lower-cased word,
            over the ASCII names it is the longest word of.
        """
        names = self.living_names
        by_word: dict[str, list[str]] = {}
        for name in filter(str.isascii, names):
            words = _WORD_RE.findall(name.lower())
            by_word.setdefault(max(words, key=len) if words else "", []).append(name)
        return (
            name_pattern(names),
            name_pattern(name for name in names if not name.isascii()),
            {word: name_pattern(group) for word, group in by_word.items()},
        )

    def names_living_person(self, text: Any, *, one_word: bool = True) -> bool:
        """Return whether free text names someone redacted as living.

        A value that does is withheld whole, since the rest of it is about
        that person too. Runs of whitespace are folded first, so a name
        broken across a ``CONT`` line still matches, and slashes, quotes and
        parentheses are dropped.

        The answer is that of :func:`name_pattern` over every living name,
        less matches of one word when *one_word* is false.
        An ASCII text is scanned only for the names it could hold, which
        keeps a large file fast: an ASCII name matches ASCII text only if
        its longest word is one of the text's words, lower-cased. Outside
        ASCII, ``re.IGNORECASE`` and ``str.lower()`` disagree (dotless i), so
        such a text gets the full pattern, as do the names that are not
        ASCII.

        :param text: The value of any GEDCOM line, or ``None``.
        :param one_word: Whether a name of one word counts. It is all that
            some people are recorded by, and in a note it means them; in any
            other value it is more often a place or another surname.
        :return: ``True`` when *text* holds one of :attr:`living_names`.
        """
        if not text or not self.living_names:
            return False
        whole, not_ascii, by_word = self._living_patterns
        folded = _fold_name(str(text))
        if not folded.isascii():
            patterns = [whole]
        else:
            words = set(_WORD_RE.findall(folded.lower())) | {""}
            patterns = [not_ascii, *(by_word[word] for word in words & by_word.keys())]
        return any(
            one_word or " " in m.group() for pattern in patterns for m in pattern.finditer(folded)
        )

    def _public(self, value: Any, *, tag: str = "") -> Any:
        """Return *value*, or ``None`` when it names someone redacted as living.

        :param value: The value of a GEDCOM line, or ``None``.
        :param tag: The line's tag. A name of one word counts in a ``NOTE`` only.
        :return: *value* or ``None``.
        """
        return None if self.names_living_person(value, one_word=tag == "NOTE") else value

    def _private_value_spans(self, rec: Any, gedcom: GedcomFile) -> Iterator[tuple[int, int]]:
        """Yield the line span of every value under *rec* that names a living person.

        A person's own ``NAME`` is passed over: only people who are not
        living get this far.

        :param rec: A ged4py record or sub-record.
        :param gedcom: The open file *rec* came from.
        :return: ``(lineno, end_lineno)`` per value, with its continuation
            lines and everything under it.
        """
        for sub in rec.sub_records:
            if not isinstance(sub.value, tuple) and self.names_living_person(
                sub.value, one_word=sub.tag == "NOTE"
            ):
                yield gedcom.structure_span(sub.offset)
            else:
                yield from self._private_value_spans(sub, gedcom)

    def private_spans(self) -> dict[str, dict[str, tuple[int, int]]]:
        """Return every line span ``pack()`` must never show, by source file.

        Four kinds of line are private:

        - A living-redacted person's record. :meth:`_living_person`
          deliberately omits the real span from the graph so a query against
          a redacted person cannot ground a snippet back to their record. But
          ``pack()``'s context padding is computed per *node*, and a
          legitimate neighbor's padded window can still run past its own
          record into the next one in the file -- if that neighbor is a
          redacted living person, their real record leaks through a snippet
          that "belongs" to someone else entirely.
        - A ``FAM`` record with a living husband or wife
          (:meth:`has_living_spouse`): its ``MARR`` date and place are facts
          about a living person. The family node carries no span either.
        - A line whose value names a living person
          (:meth:`names_living_person`), whatever its tag, on any record and
          at any depth, with its continuation lines and everything under it;
          and a level-0 record, such as a shared ``NOTE``, whose own value
          does.
        - A ``SUBM`` record: the submitter's name, postal address,
          phone and email. It is no part of the family history, it usually
          sits right above the first ``INDI``, and it is clipped whether or
          not living-person redaction is on.

        ``GenealogyKG.pack()`` uses this to clip those lines back out,
        regardless of which node's snippet they turned up in.

        :return: ``{source_path: {key: (lineno, end_lineno)}}``, only for
            files that hold a private line. A key is a record's xref, or
            ``"<xref>:<lineno>"`` for a line inside a record.
        """
        result: dict[str, dict[str, tuple[int, int]]] = {}
        for source in self.sources:
            rel_path = str(Path(source))
            file_spans: dict[str, tuple[int, int]] = {}
            with GedcomFile(self.repo_path / source) as gedcom:
                spans = gedcom.spans()
                for rec in gedcom.reader.records0():
                    xref = _xref(rec) if rec.xref_id else ""
                    if (
                        rec.tag in SUBMITTER_TAGS
                        or (rec.tag == "INDI" and self.is_living(rec))
                        or (rec.tag == "FAM" and self.has_living_spouse(rec))
                        or self.names_living_person(rec.value, one_word=rec.tag == "NOTE")
                    ):
                        if xref in spans:
                            file_spans[xref] = (spans[xref].lineno, spans[xref].end_lineno)
                        elif rec.offset is not None:
                            lo, hi = gedcom.structure_span(rec.offset)
                            file_spans[f"{xref}:{lo}"] = (lo, hi)
                        continue
                    for lo, hi in self._private_value_spans(rec, gedcom):
                        file_spans[f"{xref}:{lo}"] = (lo, hi)
            if file_spans:
                result[rel_path] = file_spans
        return result

    def node_kinds(self) -> list[str]:
        """Return the node kinds this extractor emits.

        :return: ``["person", "family", "event", "place", "source"]``.
        """
        return list(NODE_KINDS)

    def edge_kinds(self) -> list[str]:
        """Return the edge relations this extractor emits.

        :return: The relations listed in :data:`EDGE_KINDS`.
        """
        return list(EDGE_KINDS)

    def extract(self) -> Iterator[NodeSpec | EdgeSpec]:
        """Yield the graph for every configured source file.

        :return: Iterator of :class:`NodeSpec` and :class:`EdgeSpec` objects.
        """
        place_ids: dict[str, str] = {}
        for source in self.sources:
            yield from self._extract_file(Path(source), place_ids)

    # ------------------------------------------------------------------
    # Per file
    # ------------------------------------------------------------------

    def _extract_file(
        self, rel_path: Path, place_ids: dict[str, str]
    ) -> Iterator[NodeSpec | EdgeSpec]:
        """Extract every source, family and person node from one GEDCOM file.

        Sources first, then families, then people -- families and people
        both cite sources by xref, and _person() needs nothing from
        _family() (spouse/parent phrasing walks the GEDCOM record directly,
        not the family nodes already yielded).

        :param rel_path: The file's path, relative to ``repo_path``.
        :param place_ids: Shared place-id cache across every file in this
            build, so the same place text resolves to the same node.
        :return: Every node and edge this file contributes.
        """
        abs_path = self.repo_path / rel_path
        rel_str = str(rel_path)
        with GedcomFile(abs_path) as gedcom:
            spans = gedcom.spans()
            recorded_at = self._recorded_at(gedcom)

            for src in gedcom.records("SOUR"):
                yield from self._source(src, rel_str, spans)
            for fam in gedcom.records("FAM"):
                yield from self._family(fam, rel_str, spans, recorded_at, place_ids, gedcom)
            for ind in gedcom.records("INDI"):
                yield from self._person(ind, rel_str, spans, recorded_at, place_ids, gedcom)

    @staticmethod
    def _recorded_at(gedcom: GedcomFile) -> str | None:
        """Return the GEDCOM header's own export date, if it has one.

        :param gedcom: The open file to read the header from.
        :return: ISO date string, or ``None`` when the header carries no
            simple date (used as the ``recorded_at`` temporal key on every
            node this file contributes).
        """
        header_dv = gedcom.header_date()
        if header_dv is not None and header_dv.kind == DateValueTypes.SIMPLE:
            return iso_date(header_dv.date)
        return None

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------

    def _source(self, src: Any, rel_path: str, spans: dict[str, RecordSpan]) -> Iterator[NodeSpec]:
        """Yield one ``source`` node for a GEDCOM ``SOUR`` record.

        :param src: A ged4py ``SOUR`` record.
        :param rel_path: The owning file's path, relative to ``repo_path``.
        :param spans: This file's xref -> line-span map, from
            :meth:`~genealogy_kg.gedcom.GedcomFile.spans`.
        :return: The single ``source:<xref>`` node.
        """
        xref = _xref(src)
        span = spans.get(xref)
        title = self._public(src.sub_tag_value("TITL")) or xref
        author = self._public(src.sub_tag_value("AUTH"))
        publ = self._public(src.sub_tag_value("PUBL"))
        lines = [f"Source: {title}"]
        if author:
            lines.append(f"Author: {author}")
        if publ:
            lines.append(f"Publication: {publ}")
        yield NodeSpec(
            node_id=f"source:{xref}",
            kind="source",
            name=str(title),
            qualname=str(title),
            source_path=rel_path,
            lineno=span.lineno if span else None,
            end_lineno=span.end_lineno if span else None,
            docstring="\n".join(lines),
            metadata={"gedcom_xref": xref},
        )

    def _cites(self, subject_id: str, rec: Any) -> Iterator[EdgeSpec]:
        """Yield a ``CITES`` edge for every ``SOUR`` citation on a record.

        :param subject_id: Node id of the citing node (a person, family or
            event).
        :param rec: The ged4py record to read ``SOUR`` sub-tags from.
        :return: One edge per source citation with an xref (bare
            ``SOUR <text>`` lines with no xref are not citations to a
            ``source`` node and are skipped).
        """
        for s in rec.sub_tags("SOUR"):
            if getattr(s, "tag", None) == "SOUR" and getattr(s, "xref_id", None):
                yield EdgeSpec(subject_id, f"source:{_xref(s)}", "CITES")

    # ------------------------------------------------------------------
    # Families
    # ------------------------------------------------------------------

    def _family(
        self,
        fam: Any,
        rel_path: str,
        spans: dict[str, RecordSpan],
        recorded_at: str | None,
        place_ids: dict[str, str],
        gedcom: GedcomFile,
    ) -> Iterator[NodeSpec | EdgeSpec]:
        """Yield a ``family`` node, its membership/marriage edges, and its ``MARR`` event.

        A living spouse's marriage date is a date about a living person, so
        it is dropped, with the node's line span -- see
        :meth:`has_living_spouse` -- but the family keeps its structure
        (members, ``SPOUSE_IN``/``CHILD_IN``/``PARENT_OF`` edges).

        :param fam: A ged4py ``FAM`` record.
        :param rel_path: The owning file's path, relative to ``repo_path``.
        :param spans: This file's xref -> line-span map.
        :param recorded_at: This file's header export date, if any.
        :param place_ids: Shared place-id cache; passed through to the
            ``MARR`` event's own place resolution.
        :param gedcom: The open file, for the ``MARR`` event's source line.
        :return: The family node, its edges, and the ``MARR`` event's own
            node/edges (attributed to the family, not double-counted).
        """
        xref = _xref(fam)
        span = spans.get(xref)
        husb = fam.sub_tag("HUSB")
        wife = fam.sub_tag("WIFE")
        children = list(fam.sub_tags("CHIL"))
        marr = fam.sub_tag("MARR")

        husb_name = self._name(husb) if husb else None
        wife_name = self._name(wife) if wife else None
        name = " & ".join(n for n in (husb_name, wife_name) if n) or f"Family {xref}"

        # A living spouse's marriage date is a date about a living person:
        # the family keeps its structure but not its MARR details, and no
        # line span, so pack() cannot quote the record (see _living_person).
        if self.has_living_spouse(fam):
            marr = None
            span = None
        marr_date = self._public(marr.sub_tag_value("DATE")) if marr else None
        marr_place = self._public(marr.sub_tag_value("PLAC")) if marr else None

        lines = [f"Family: {name}."]
        if marr_date:
            where = f" in {marr_place}" if marr_place else ""
            lines.append(f"Married {marr_date}{where}.")
        if children:
            lines.append("Children: " + ", ".join(self._name(c) for c in children) + ".")

        metadata: dict[str, Any] = {"gedcom_xref": xref}
        metadata.update(temporal_keys(marr_date, recorded_at=recorded_at))

        yield NodeSpec(
            node_id=f"family:{xref}",
            kind="family",
            name=name,
            qualname=name,
            source_path=rel_path,
            lineno=span.lineno if span else None,
            end_lineno=span.end_lineno if span else None,
            docstring=" ".join(lines),
            metadata=metadata,
        )

        family_id = f"family:{xref}"
        if husb:
            yield EdgeSpec(f"person:{_xref(husb)}", family_id, "SPOUSE_IN")
        if wife:
            yield EdgeSpec(f"person:{_xref(wife)}", family_id, "SPOUSE_IN")
        if husb and wife:
            yield EdgeSpec(f"person:{_xref(husb)}", f"person:{_xref(wife)}", "MARRIED_TO")
        for child in children:
            child_id = f"person:{_xref(child)}"
            yield EdgeSpec(child_id, family_id, "CHILD_IN")
            if husb:
                yield EdgeSpec(f"person:{_xref(husb)}", child_id, "PARENT_OF")
            if wife:
                yield EdgeSpec(f"person:{_xref(wife)}", child_id, "PARENT_OF")

        yield from self._cites(family_id, fam)
        if marr:
            # The MARR event's own SOUR citations are attributed to the event
            # node inside _event(), not to the family -- one attribution, not two.
            yield from self._event(
                family_id, xref, "MARR", marr, 1, rel_path, gedcom, recorded_at, place_ids
            )

    # ------------------------------------------------------------------
    # People
    # ------------------------------------------------------------------

    def _person(
        self,
        ind: Any,
        rel_path: str,
        spans: dict[str, RecordSpan],
        recorded_at: str | None,
        place_ids: dict[str, str],
        gedcom: GedcomFile,
    ) -> Iterator[NodeSpec | EdgeSpec]:
        """Yield a ``person`` node -- redacted, if living -- from a GEDCOM ``INDI`` record.

        Builds the person's prose summary (name, sex, birth/death, occupation,
        parents, spouses, notes) that the semantic index searches over. When
        :meth:`is_living` is true, delegates to ``_living_person`` instead
        and returns early: no name, dates, events, notes or citations are
        emitted, only the bare node the graph needs to keep lineage edges
        walkable.

        :param ind: A ged4py ``INDI`` record.
        :param rel_path: The owning file's path, relative to ``repo_path``.
        :param spans: This file's xref -> line-span map.
        :param recorded_at: This file's header export date, if any.
        :param place_ids: Shared place-id cache, unused directly here but
            threaded through for symmetry with ``_family``/``_event``.
        :param gedcom: The open file, unused directly here (kept for the
            same reason as ``place_ids``).
        :return: The person node.
        """
        xref = _xref(ind)
        span = spans.get(xref)
        sex = ind.sub_tag_value("SEX")
        if self.is_living(ind):
            yield from self._living_person(xref, rel_path, sex)
            return
        name = ind.name.format()
        surname = ind.name.surname or ""
        given = ind.name.given or ""
        qualname = f"{surname}, {given}".strip(", ") or name

        birth = _first_event(ind, ("BIRT", "BAPM", "CHR"))
        death = _first_event(ind, ("DEAT", "BURI"))
        occu = self._public(ind.sub_tag_value("OCCU"))
        father = ind.father
        mother = ind.mother

        lines = [name + (f" ({_sex_word(sex)})" if sex else "") + "."]
        if birth is not None:
            lines.append(self._event_sentence("Born", birth))
        if death is not None:
            lines.append(self._event_sentence("Died", death))
        if occu:
            lines.append(f"Occupation: {occu}.")
        parents = [self._name(p) for p in (father, mother) if p]
        if parents:
            lines.append("Parents: " + " and ".join(parents) + ".")
        spouses = self._spouse_phrases(ind, xref)
        if spouses:
            lines.append("Spouse(s): " + "; ".join(spouses) + ".")
        note = self._public(ind.sub_tag_value("NOTE"), tag="NOTE")
        if note:
            lines.append(f"Notes: {note}")

        metadata: dict[str, Any] = {"gedcom_xref": xref}
        if sex:
            metadata["sex"] = str(sex)
        if surname:
            metadata["surname"] = surname
        metadata.update(
            person_temporal_keys(
                self._public(birth.sub_tag_value("DATE")) if birth else None,
                self._public(death.sub_tag_value("DATE")) if death else None,
                recorded_at=recorded_at,
            )
        )

        yield NodeSpec(
            node_id=f"person:{xref}",
            kind="person",
            name=name,
            qualname=qualname,
            source_path=rel_path,
            lineno=span.lineno if span else None,
            end_lineno=span.end_lineno if span else None,
            docstring="\n".join(lines),
            metadata=metadata,
        )

        yield from self._cites(f"person:{xref}", ind)

        counts: dict[str, int] = {}
        for tag in EVENT_TAGS:
            for ev in ind.sub_tags(tag):
                counts[tag] = counts.get(tag, 0) + 1
                yield from self._event(
                    f"person:{xref}",
                    xref,
                    tag,
                    ev,
                    counts[tag],
                    rel_path,
                    gedcom,
                    recorded_at,
                    place_ids,
                )

    def _living_person(self, xref: str, rel_path: str, sex: Any) -> Iterator[NodeSpec]:
        """Emit the redacted stand-in for a living person: no name, dates or events.

        ``lineno``/``end_lineno`` are deliberately omitted (never taken from
        ``span``), not just the name and dates: ``KGModule.pack()`` grounds
        snippets by re-reading the source file at a node's line span, so a
        real span here would hand back the living person's actual GEDCOM
        record -- name, dates, notes and all -- defeating the redaction
        above it entirely. With no span, ``pack()`` skips the snippet.
        """
        metadata: dict[str, Any] = {"gedcom_xref": xref, "living": True}
        if sex:
            metadata["sex"] = str(sex)
        yield NodeSpec(
            node_id=f"person:{xref}",
            kind="person",
            name=LIVING_NAME,
            qualname=LIVING_NAME,
            source_path=rel_path,
            lineno=None,
            end_lineno=None,
            docstring=(
                f"Living person; details withheld (living_cutoff_years={self.living_cutoff_years})."
            ),
            metadata=metadata,
        )

    def _event_sentence(self, verb: str, ev: Any) -> str:
        """Render one line of a person's summary, e.g. ``"Born 1820 in Yorkshire."``.

        :param verb: The lead word, e.g. ``"Born"``/``"Died"``.
        :param ev: The event's ged4py record, for its ``DATE``/``PLAC``.
        :return: A single sentence, date and place included where present.
        """
        bits = [verb]
        date = self._public(ev.sub_tag_value("DATE"))
        place = self._public(ev.sub_tag_value("PLAC"))
        if date:
            bits.append(str(date))
        if place:
            bits.append(f"in {place}")
        return " ".join(bits) + "."

    def _spouse_phrases(self, ind: Any, xref: str) -> list[str]:
        """Return one phrase per spouse for a person's summary, e.g. ``"Mary Ashcombe, married 1846"``.

        Withholds a living spouse's name (``LIVING_NAME``) and marriage
        date -- the family the marriage belongs to still keeps its
        structure via ``_family``, this only guards the prose attached to
        the *other* spouse's person node.

        :param ind: The person's ged4py ``INDI`` record.
        :param xref: That person's own xref, to pick the *other* spouse out
            of each family they belong to.
        :return: One phrase per family this person is a spouse in.
        """
        phrases: list[str] = []
        for fam in ind.sub_tags("FAMS"):
            husb = fam.sub_tag("HUSB")
            wife = fam.sub_tag("WIFE")
            spouse = wife if (husb and _xref(husb) == xref) else husb
            if spouse is None:
                continue
            living = self.is_living(spouse)
            marr = None if living else fam.sub_tag("MARR")
            md = self._public(marr.sub_tag_value("DATE")) if marr else None
            phrase = LIVING_NAME if living else spouse.name.format()
            if md:
                phrase += f", married {md}"
            phrases.append(phrase)
        return phrases

    # ------------------------------------------------------------------
    # Events and places (shared by families and people)
    # ------------------------------------------------------------------

    def _event(
        self,
        owner_id: str,
        owner_xref: str,
        tag: str,
        ev: Any,
        ordinal: int,
        rel_path: str,
        gedcom: GedcomFile,
        recorded_at: str | None,
        place_ids: dict[str, str],
    ) -> Iterator[NodeSpec | EdgeSpec]:
        """Yield an ``event`` node for one GEDCOM event, plus its edges.

        Node id is ``event:<owner_xref>:<TAG>``, or ``:<TAG>:<ordinal>`` past
        the first of the same tag on one owner (e.g. a second ``RESI``).
        Emits ``HAS_EVENT`` from the owner, and ``OCCURRED_AT`` to a
        ``place`` node (via :meth:`_place`) when the event names one.

        :param owner_id: Node id of the person or family this event belongs
            to (e.g. ``person:I1`` for a birth, ``family:F1`` for a ``MARR``).
        :param owner_xref: That owner's bare xref, used to build the event id.
        :param tag: The GEDCOM event tag, e.g. ``"BIRT"``, ``"MARR"``.
        :param ev: The event's ged4py record.
        :param ordinal: 1-based occurrence of this tag on this owner.
        :param rel_path: The owning file's path, relative to ``repo_path``.
        :param gedcom: The open file, for the event's source line.
        :param recorded_at: This file's header export date, if any.
        :param place_ids: Shared place-id cache across the whole build.
        :return: The event node, its ``HAS_EVENT``/``OCCURRED_AT`` edges, the
            place node if new, and any ``CITES`` edges the event carries.
        """
        suffix = f":{tag}" if ordinal == 1 else f":{tag}:{ordinal}"
        event_id = f"event:{owner_xref}{suffix}"
        line = gedcom.line_of(ev.offset)
        date_val = self._public(ev.sub_tag_value("DATE"))
        place = self._public(ev.sub_tag_value("PLAC"))
        note = self._public(ev.sub_tag_value("NOTE"), tag="NOTE")

        label = _EVENT_LABELS.get(tag, tag.title())
        parts = [label]
        if date_val:
            parts.append(str(date_val))
        if place:
            parts.append(f"in {place}")
        name = " ".join(parts)

        docstring_lines = [name]
        if note:
            docstring_lines.append(str(note))

        metadata: dict[str, Any] = {"gedcom_tag": tag}
        metadata.update(temporal_keys(date_val, recorded_at=recorded_at))

        yield NodeSpec(
            node_id=event_id,
            kind="event",
            name=name,
            qualname=event_id,
            source_path=rel_path,
            lineno=line,
            end_lineno=line,
            docstring="\n".join(docstring_lines),
            metadata=metadata,
        )
        yield EdgeSpec(owner_id, event_id, "HAS_EVENT")

        if place:
            pid = yield from self._place(str(place), rel_path, place_ids)
            yield EdgeSpec(event_id, pid, "OCCURRED_AT")

        yield from self._cites(event_id, ev)

    def _place(
        self, place_str: str, rel_path: str, place_ids: dict[str, str]
    ) -> Generator[NodeSpec | EdgeSpec, None, str]:
        """Emit a place and, via ``WITHIN``, every enclosing place not yet seen.

        Each level of ``"Cincinnati, Hamilton, Ohio, USA"`` becomes its own
        ``place`` node the first time it appears in any string; the chain
        stops at the first level already emitted, whose own ancestors were
        emitted with it. ``place_ids`` is keyed by the normalised level
        string, so ``"A,B"`` and ``"A, B"`` share one node.

        :return: The node id of the innermost place.
        """
        chain = place_hierarchy(place_str)
        previous: str | None = None
        for level in chain:
            pid = place_ids.get(level)
            seen = pid is not None
            if pid is None:
                pid = f"place:{place_slug(level)}"
                place_ids[level] = pid
                yield NodeSpec(
                    node_id=pid,
                    kind="place",
                    name=level,
                    qualname=level,
                    source_path=rel_path,
                    docstring=f"Place: {level}",
                    metadata={},
                )
            if previous is not None:
                yield EdgeSpec(previous, pid, "WITHIN")
            if seen:
                break
            previous = pid
        return place_ids[chain[0]]
