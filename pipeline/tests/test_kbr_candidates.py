from types import SimpleNamespace

from bhb.kbr import Book, parse_record
from bhb.kbr_candidates import Earlier, distinct, listed, publication, tokens
from bhb.vabb_candidates import Known, candidate_row, ris

RECORD = """<header><identifier>KBR1</identifier></header><oai_dc:dc>
<dc:title>Migratie in België : in 21 vragen / Jean-Michel Lafleur ; vertaald door Antoine Pennewaert</dc:title><dc:type>Livre</dc:type>
<dc:creator>Lafleur, Jean-Michel. Auteur</dc:creator><dc:creator>Pennewaert, Antoine. Traducteur</dc:creator>
<dc:creator>Fadil, Nadia (1978-....). Directeur de la publication</dc:creator>
<dc:publisher>Universitaire Pers Leuven</dc:publisher><dc:subject>Émigration et immigration</dc:subject>
<dc:publisher>Universitaire Pers Leuven. Leuven</dc:publisher><dc:identifier>https://uurl.kbr.be/bib/1</dc:identifier>
<dc:language>néerlandais</dc:language><dc:identifier>978 94 6270 148 9</dc:identifier><callnumber>BB A 2025 10.423</callnumber></oai_dc:dc>"""


def test_a_kbr_book_keeps_its_authors_and_editors_but_not_its_translator():
    pub = publication(parse_record(RECORD))
    assert (pub.title, pub.year, pub.language, pub.shelf) == ("Migratie in België : in 21 vragen", 2025, "dut", "BB A")
    assert pub.names == ["Lafleur (Jean-Michel)"] and pub.editor_names == ["Fadil (Nadia)"]
    assert (pub.publisher, pub.place) == ("Universitaire Pers Leuven", "Leuven")
    assert {"pub_universitaire_pers_leuven", "place_leuven", "sub_immigration", "isbn", "editors"} <= set(tokens(pub))


def test_what_the_bibliography_knew_is_counted_before_the_books_own_volume():
    known = Known({"lafleur": [2024]}, {}, {}, {})
    pub = publication(parse_record(RECORD))  # deposited in 2025, so perhaps of the volume 2023
    assert Earlier(known).tokens(pub) == []
    assert Earlier(Known({"lafleur": [2020]}, {}, {}, {})).tokens(pub) == ["known_author"]
    assert pub.year == 2025


def _book(number, title, year=2021, creators=("Horge, Jan. Auteur",), publishers=("Archives. Bruxelles",)):
    return publication(Book(number, title, list(creators), list(publishers), [], year))


def _entry(key, title, family, year=2020, kind="book", subtitle=None):
    return SimpleNamespace(id=key, role="entry", source="manuscript", type=kind, bgb_year=year, year=year, title=title, subtitle=subtitle,
                           persons=[SimpleNamespace(family=family)], publisher=SimpleNamespace(name="Archives"))


def test_a_listed_book_is_found_by_its_link_and_by_a_title_that_differs_a_little(tmp_path):
    pubs = {pub.id: pub for pub in (
        _book("1", "Inventaire des archives de la commune de Franc-Waret : dépot 2016"),
        _book("2", "Démocratie et citoyenneté"),
        _book("3", "Eddy Merckx, een leven"),
        _book("4", "De vorsten van Brabant", year=2026),
    )}
    matches = tmp_path / "kbr.csv"
    matches.write_text("id,chapters,kbr\nbhb:2020-9,,3\nvolume:x,bhb:2020-8;bhb:2020-7,2\nbhb:1990-1,,4\n", encoding="utf-8")
    records = [_entry("bhb:2020-1", "Inventaire des archives de la commune de Franc-Waret", "Horge", subtitle="dépôt 2016"),
               _entry("bhb:2020-9", "Merckx", "Iemand"), _entry("bhb:2020-8", "Un chapitre", "Pitseys", kind="chapter"),
               _entry("bhb:2020-5", "De vorsten van Brabant", "Horge")]
    # 1 differs in a letter; 2 holds a listed chapter; 3 is linked; 4 was deposited six years later: another edition.
    assert listed(records, pubs, matches) == {"1", "2", "3"}


def test_a_book_kbr_holds_twice_is_proposed_once():
    found = [(_book("1", "Gent"), 0.9), (_book("2", "Gent"), 0.8), (_book("3", "Gent", creators=("Ander, Els. Auteur",)), 0.7)]
    assert [pub.id for pub, _ in distinct(found)] == ["1", "3"]
    # A long title is the same book whoever KBR gives as its author; a short one is not.
    long = "De graven van het kerkhof van Gent"
    found = [(_book("4", long), 0.9), (_book("5", long, creators=("Ander, Els. Auteur",)), 0.8)]
    assert [pub.id for pub, _ in distinct(found)] == ["4"]
    # Of two records of one book, the one with its people.
    found = [(_book("6", long, creators=()), 0.9), (_book("7", long), 0.8)]
    assert [pub.id for pub, _ in distinct(found)] == ["7"]


def test_a_kbr_candidate_is_a_book_in_ris_with_its_publisher_and_its_deposit():
    row = {**candidate_row(publication(parse_record(RECORD)), 0.95, source="KBR, Belgian Bibliography"), "deposited": 2025}
    row.pop("year")
    lines = ris(row).splitlines()
    assert lines[0] == "TY  - BOOK" and not any(line.startswith("PY") for line in lines)
    for line in ("AU  - Lafleur, Jean-Michel", "ED  - Fadil, Nadia", "PB  - Universitaire Pers Leuven", "CY  - Leuven", "KW  - source:kbr"):
        assert line in lines
    assert "deposited 2025" in lines[-3]
