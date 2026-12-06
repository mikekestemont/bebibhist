"""Candidates for the years still to be collected, from KBR's Belgian Bibliography (`docs/IMPLEMENTATION_PLAN.md` §4k).

The books of the legal deposit in the harvest of ``bhb identifiers kbr-harvest``, scored by the model of
``bhb.vabb_candidates`` trained on the deposits of 2018–2021: a book matched to an entry, or the volume of listed
chapters, is one the bibliography took. Nothing is fetched for that. The copy gives no year of publication, only the
year of the deposit (of the books of a volume, two in five were deposited in its year, as many the year after, the rest
later), so the year comes from KBR's fuller records, as far as they are in the cache; ``--fetch`` asks for the others.
The candidates are machine-proposed, internal, and for review in the same inbox as VABB's and Crossref's.
"""

from __future__ import annotations

import copy
import csv
import re
from collections import defaultdict
from pathlib import Path

from rapidfuzz import fuzz

from bhb.identifiers import same_name
from bhb.kbr import Book, _words, parse_name
from bhb.textutil import fold
from bhb.vabb import Publication

TRAIN_YEARS = range(2018, 2021)  # years of deposit
TEST_YEARS = range(2021, 2022)
# The books of a volume are deposited in its year and the two after (97 %).
DEPOSITED_WITHIN = 2
GROUP_A = 0.9
THRESHOLD = 0.7
SOURCE = "KBR, Belgian Bibliography"
LANGUAGES = {"néerlandais": "dut", "français": "fre", "anglais": "eng", "allemand": "ger", "latin": "lat", "italien": "ita", "espagnol": "spa"}

_AUTHOR = re.compile(r"Auteur|Author|Scénariste", re.I)
_EDITOR = re.compile(r"Directeur de la publication|R[ée]dact|Redakt|[ÉE]diteur|Editor|Compil|Coordinat|Herausgeber", re.I)


def _written(name) -> str:
    """"Fadil (Nadia)": the dates KBR leaves open, "(1978-....)" or "(19..-)", are no part of the given name."""
    given = re.sub(r"\s*\([\d.]*\s*-.*$", "", name.given).strip(" ,")
    return f"{name.family} ({given})" if given else name.family


def publication(book: Book) -> Publication:
    """A KBR book in the shape of a VABB publication, for the same model and the same output: its authors and editors
    (not its illustrators and translators), its publisher and place, and the year of deposit as its year."""
    authors, editors = [], []
    for creator in book.creators:
        name = parse_name(creator)
        if name and _AUTHOR.search(creator):
            authors.append(name)
        elif name and _EDITOR.search(creator):
            editors.append(name)
        elif name and ". " not in creator:  # no role given
            authors.append(name)
    placed = next((publisher.rsplit(". ", 1)[1] for publisher in book.publishers if ". " in publisher), "")
    return Publication(
        id=book.number, title=book.title, type="book", year=book.shelf_year, families=[name.family for name in authors],
        editors=[name.family for name in editors], names=[_written(name) for name in authors], editor_names=[_written(name) for name in editors],
        isbn=list(book.isbn), language=LANGUAGES.get(book.language, book.language), disciplines=list(book.subjects),
        url=f"https://uurl.kbr.be/bib/{book.number}", publisher=book.publishers[0] if book.publishers else "", place=placed, shelf=book.shelf,
    )


def tokens(pub: Publication) -> list[str]:
    """What KBR adds to the title: the publisher, its place, the words of the subjects and the kind of shelf mark."""
    found = [f"pub_{fold(pub.publisher).replace(' ', '_')[:40]}" if pub.publisher else "pub_none", f"shelf_{pub.shelf}"]
    found += [f"place_{fold(pub.place).replace(' ', '_')[:30]}"] if pub.place else []
    found += [f"sub_{word}" for subject in pub.disciplines for word in fold(subject).split() if len(word) >= 4]
    return found + ["isbn" if pub.isbn else "isbn_none", "author" if pub.families else "author_none", "editors" if pub.editors else "editors_none"]


class Earlier:
    """What the bibliography knew before a book's own volume, which can be three years before its deposit: a model
    that looked at later volumes would see its answer."""

    def __init__(self, known) -> None:
        self.known = known

    def tokens(self, pub: Publication) -> list[str]:
        before = copy.copy(pub)
        before.year = (pub.year or 9999) - DEPOSITED_WITHIN
        return [token for token in self.known.tokens(before) if token != "known_journal"]


def _main(title: str) -> str:
    return fold(re.split(r"\s+[:;]\s+|\.\s+(?=[A-ZÀ-Ý])", title, maxsplit=1)[0])


def listed(records, pubs: dict[str, Publication], matches: Path) -> set[str]:
    """The books an entry lists: those of ``build/identifiers/kbr.csv`` (the entry's book, or the volume of its
    chapters), and those it misses because the titles differ in a letter or a subtitle (a title at 85 with an author or
    editor in common, or at 93 with the publisher)."""
    entries = {record.id: record for record in records
               if record.role == "entry" and record.source != "vsmart" and (record.bgb_year or 0) >= min(TRAIN_YEARS) - 3}
    found: set[str] = set()
    linked: set[str] = set()
    with matches.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            ids = row["chapters"].split(";") if row["id"].startswith("volume:") else [row["id"]]
            if any(key in entries for key in ids):
                found.add(row["kbr"])
                linked.update(ids)
    postings: dict[str, list[Publication]] = defaultdict(list)
    for pub in pubs.values():
        for word in set(_words(pub.title)):
            postings[word].append(pub)
    for record in entries.values():
        if record.type == "book" and record.title and record.id not in linked:
            found.update(pub.id for pub in [_same_book(record, postings)] if pub)
    return found


def _same_book(record, postings) -> Publication | None:
    title = fold(" ".join(filter(None, (record.title, record.subtitle))))
    main = _main(record.title)
    rare = sorted((word for word in _words(title) if word in postings), key=lambda word: len(postings[word]))[:4]
    families = [person.family for person in record.persons if person.family]
    publisher = _words(record.publisher.name) if record.publisher and record.publisher.name else set()
    best: tuple[float, Publication] | None = None
    for pub in {pub.id: pub for word in rare if len(postings[word]) < 1500 for pub in postings[word]}.values():
        if not -1 <= (pub.year or 0) - (record.year or record.bgb_year) <= 3:
            continue
        theirs = _main(pub.title)
        short = min(len(main.split()), len(theirs.split())) < 3
        same = max(fuzz.ratio(title, fold(pub.title)), 0 if short else fuzz.ratio(main, theirs))
        person = any(same_name(ours, name) for ours in families for name in pub.families + pub.editors)
        if (same >= 85 and person) or (same >= 93 and len(title.split()) >= 3 and publisher & _words(pub.publisher)):
            if best is None or same > best[0]:
                best = (same, pub)
    return best[1] if best else None


def distinct(found: list[tuple[Publication, float]]) -> list[tuple[Publication, float]]:
    """One of the records KBR has of a book (a copy, a printing, the author as publisher in two spellings): the same
    title, and with a title of fewer than five words ("Belgiques") the same first author or editor too. The one that
    has its people and its ISBN stays, with its own score; of two alike the better one, which comes first."""
    kept: dict[tuple[str, str], tuple[Publication, float]] = {}
    for pub, value in found:
        title = fold(pub.title)
        person = "" if len(title.split()) >= 5 else fold((pub.families + pub.editors + [pub.publisher])[0])
        if (title, person) not in kept or _filled(pub) > _filled(kept[title, person][0]):
            kept[title, person] = (pub, value)
    return sorted(kept.values(), key=lambda pair: -pair[1])


def _filled(pub: Publication) -> int:
    return bool(pub.families or pub.editors) + bool(pub.isbn)
