"""Scoring of Crossref candidates, without the network."""

from bhb.identifiers import accept, best_match, numbers_agree, query_params, same_name, score, title_language
from bhb.model import Host, Person, Publisher, Record


def _record(title="Criminaliteit in Gent in de vorige eeuw", subtitle=None, family="Rys", pages="191-197", year=2017):
    return Record(
        id="bhb:vs-1", source="vsmart", bgb_year=2017, type="article", title=title, subtitle=subtitle, year=year,
        persons=[Person(family=family)], host=Host(title="Ghendtsche Tydinghen", pages=pages),
    )


def _item(title="Criminaliteit in Gent in de vorige eeuw.", family="Rys", page="191-197", year=2017, doi="10.21825/gt.v46i3.16912"):
    return {
        "DOI": doi, "title": [title], "author": [{"family": family, "given": "C."}],
        "container-title": ["Ghendtsche Tydinghen"], "issued": {"date-parts": [[year, 5, 1]]}, "page": page,
    }


def test_the_same_article_is_accepted():
    features = score(_record(), _item())
    assert features["title"] >= 95 and features["author"] and features["year"] and features["page"]
    assert accept(features)


def test_s_n_is_no_author_and_does_not_reject_a_match():
    record = _record(family="s.n.")
    assert score(record, _item())["author"] is None
    assert accept(score(record, _item()))
    assert "s.n." not in query_params(record)["query.bibliographic"]


def test_an_ocr_error_in_the_title_still_matches_when_everything_else_agrees():
    record = _record(title="Hildegard von Bingen en de Seivias")
    item = _item(title="Hildegard von Bingen en de Scivias")
    assert accept(score(record, item))
    assert best_match(record, {"message": {"items": [item]}}).their_title == "Hildegard von Bingen en de Scivias"


def test_a_different_article_in_the_same_journal_is_rejected():
    item = _item(title="De Gentse bisschop Antoon Triest op bezoek", family="Verbeke", page="12-30")
    assert not accept(score(_record(), item))


def test_a_same_title_by_another_author_is_rejected():
    assert not accept(score(_record(), _item(family="Janssens")))


def test_a_series_name_for_the_journal_does_not_reject_a_match():
    item = _item()
    item["container-title"] = ["Publications du Centre Européen d'Études Bourguignonnes"]
    assert accept(score(_record(), item), 40)


def test_a_short_title_needs_the_journal_or_the_page():
    record = _record(title="Belgium", pages=None)
    item = _item(title="Belgium", page=None)
    item["container-title"] = ["Imagology"]
    assert not accept(score(record, item), len("Belgium"))


def test_one_name_in_two_spellings_is_the_same_author():
    for ours, theirs in (("Vanbruaene", "Van Bruaene"), ("Van Dyck", "Dijck"), ("Godderis", "Goddeeris"),
                         ("Quaeghebeur", "Quaghebeur"), ("Van Ysacker", "Vanysacker"), ("Vandewinkel", "Vande Winkel")):
        assert same_name(ours, theirs), (ours, theirs)
    for ours, theirs in (("Haquin", "Lamberigts"), ("Spellers", "Van Linthout"), ("Mommaers", "Vanneste")):
        assert not same_name(ours, theirs), (ours, theirs)


def test_an_edited_volume_is_compared_by_its_editor():
    record = _record(family="Bousmar")
    record.persons[0].role = "editor"
    item = _item(family="Bousmar")
    assert score(record, item)["author"] is True


def test_the_same_book_in_another_language_is_not_a_match():
    assert title_language("Hieronymus Cock: De renaissance in prent van de Lage Landen") == "nl"
    assert title_language("Hieronymus Cock. The Renaissance in Print of the Low Countries") == "en"
    assert title_language("Hieronymus Cock") is None
    record = _record(title="Hieronymus Cock: De renaissance in prent van de Lage Landen", pages=None)
    item = _item(title="Hieronymus Cock. The Renaissance in Print of the Low Countries", page=None)
    assert score(record, item)["language"] is False and not accept(score(record, item), 60, 90, 85)


def test_a_short_title_without_a_known_author_is_refused():
    record = _record(title="Conclusion", family="Maerten", pages="221-226")
    item = _item(title="Conclusion", page="301-310")
    item["author"] = []
    item["container-title"] = ["Pierre Giot, un capitaine marin arlésien « dans la tourmente »"]
    record.host.title = "Mons dans la tourmente"
    assert not accept(score(record, item), len("Conclusion"))


def test_a_book_is_not_matched_to_a_review_of_it():
    record = _record(title="Medieval Merchant Venturers. Collected studies", family="Carus-Wilson", year=1954)
    record.host = None
    record.publisher = Publisher(place="Londres", name="Methuen")
    item = _item(title="Medieval Merchant Venturers: Collected Studies.", family="Carus-Wilson", year=1955, page="374")
    item["type"] = "journal-article"
    item["container-title"] = ["Economica"]
    assert not accept(score(record, item), 60)


def test_vabb_dois_are_normalised():
    from bhb.vabb import normalise_doi

    assert normalise_doi("doi:10.1093/jsh/shs092.") == "10.1093/jsh/shs092"
    assert normalise_doi("http://dx.doi.org/10.1080/14664208.2016.1243883") == "10.1080/14664208.2016.1243883"
    assert normalise_doi("n/a") is None


def test_apply_writes_crossref_first_and_recovers_a_missing_journal(tmp_path, monkeypatch):
    import csv

    import bhb.identifiers as identifiers
    from bhb.model import Provenance

    first = _record()
    first.host.title, first.host.id = "[host record not exported]", "bhb:vs-9"
    sibling = Record(id="bhb:vs-2", source="vsmart", bgb_year=2017, type="article", title="Een ander artikel", year=2017,
                     persons=[Person(family="Rys")], host=Host(title="[host record not exported]", id="bhb:vs-9"), provenance=Provenance())
    item = _item()
    item["ISSN"] = ["07724764"]
    monkeypatch.setattr(identifiers, "_cached", lambda params, cache: {"message": {"items": [item]}})
    columns = ["id", "accepted", "doi", "isbn", "issn", "their_container"]
    with (tmp_path / "vsmart.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerow({"id": first.id, "accepted": "1", "doi": item["DOI"], "isbn": "", "issn": "", "their_container": ""})
    with (tmp_path / "vabb.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerow({"id": first.id, "accepted": "1", "doi": "doi:10.9999/other.", "isbn": "", "issn": "0772-4764", "their_container": "Ghendtsche Tydinghen"})
    identifiers.apply_identifiers([first, sibling], tmp_path, tmp_path)
    assert first.doi == item["DOI"].lower() and first.identifiers_from == {"doi": "crossref", "issn": "crossref"}
    assert first.issn == ["0772-4764"]
    assert sibling.host.title == "Ghendtsche Tydinghen" and "host-title-matched" in sibling.provenance.flags
    assert sibling.doi is None


def test_apply_rescores_a_match_whose_fields_changed_since_matching(tmp_path, monkeypatch):
    """The stored answer is found only under the old title; on the present fields the DOI still fits."""
    import csv
    import json

    import bhb.identifiers as identifiers

    item = _item()
    monkeypatch.setattr(identifiers, "_cached", lambda params, cache: None)
    (tmp_path / "old-query.json").write_text(json.dumps({"message": {"items": [item]}}), encoding="utf-8")
    record, other = _record(), _record()
    other.id, other.title = "bhb:vs-3", "Een heel andere studie over de haven van Antwerpen"
    with (tmp_path / "vsmart.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, ["id", "accepted", "doi"])
        writer.writeheader()
        writer.writerow({"id": record.id, "accepted": "0", "doi": item["DOI"]})
        writer.writerow({"id": other.id, "accepted": "1", "doi": item["DOI"]})
    identifiers.apply_identifiers([record, other], tmp_path, tmp_path)
    assert record.doi is None and other.doi is None
    identifiers.apply_identifiers([record, other], tmp_path, tmp_path, rescore=True)
    assert record.doi == item["DOI"].lower()
    assert other.doi is None  # another text: an old acceptance is not enough


def test_the_free_label_goes_when_the_doi_goes(tmp_path):
    import bhb.identifiers as identifiers

    record = _record()
    record.doi, record.free_to_read = None, True
    identifiers.open_access([record], tmp_path)
    assert record.free_to_read is None


def test_a_printed_article_is_looked_for_in_its_journal_first():
    record = _record()
    record.source, record.journal_id = "print-straive", "issn:0772-4764"
    assert query_params(record, in_journal=True)["filter"].endswith(",issn:0772-4764")
    assert "issn" not in query_params(record)["filter"]
    item = _item()
    item["container-title"] = ["Ghendtsche Tydinghen. Tijdschrift"]
    item["ISSN"] = ["0772-4764"]
    record.host.title = "Ghendtsche Tyd."
    assert score(record, item)["container"] == 100.0


def test_ocr_proposals_keep_misreadings_and_skip_plurals_and_conventions():
    from bhb.identifiers import word_differences

    assert word_differences("Een kleurijke geschiedenis van Gent", "Een kleurrijke geschiedenis van Gent") == [("kleurijke", "kleurrijke")]
    assert word_differences("Early modern painting in Antwerp", "Early modern paintings in Antwerp") == []
    assert word_differences("The Centre of Bruges", "The Center of Bruges") == []


def test_free_to_read_comes_from_openalex_or_a_persee_doi(tmp_path, monkeypatch):
    import io
    import json as json_
    import urllib.request

    from bhb.identifiers import open_access

    persee, open_, closed, bronze, green = _record(), _record(), _record(), _record(), _record()
    persee.doi, open_.doi, closed.doi = "10.3406/rbph.1955.1972", "10.21825/br.v22i4.15874", "10.1484/j.arihs.5.101852"
    bronze.doi, green.doi = "10.1484/j.rhe.3.232", "10.1017/s0000000000000001"
    answer = {"results": [{"doi": "https://doi.org/10.21825/br.v22i4.15874", "open_access": {"is_oa": True, "oa_status": "bronze"}},
                          {"doi": "https://doi.org/10.1484/j.arihs.5.101852", "open_access": {"is_oa": False, "oa_status": "closed"}},
                          {"doi": "https://doi.org/10.3406/rbph.1955.1972", "open_access": {"is_oa": False, "oa_status": "closed"}},
                          # Free on Brepols' page once, behind the paywall since; a repository copy is not at the DOI.
                          {"doi": "https://doi.org/10.1484/j.rhe.3.232", "open_access": {"is_oa": True, "oa_status": "bronze"}},
                          {"doi": "https://doi.org/10.1017/s0000000000000001", "open_access": {"is_oa": True, "oa_status": "green"}}]}
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=60: io.BytesIO(json_.dumps(answer).encode()))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    open_access([persee, open_, closed, bronze, green], tmp_path)
    assert persee.free_to_read and persee.identifiers_from["free"] == "persee"
    assert open_.free_to_read and open_.identifiers_from["free"] == "openalex"
    assert closed.free_to_read is None and bronze.free_to_read is None and green.free_to_read is None


def test_open_library_takes_only_a_work_with_one_edition():
    from bhb.openlibrary import score

    record = _record(title="Histoire des Belges et de la Belgique", family="Dumont", pages=None, year=2002)
    record.type, record.host = "book", None
    one = {"key": "/works/OL1W", "title": "Histoire des Belges et de la Belgique", "author_name": ["Georges-Henri Dumont"],
           "publish_year": [2002], "edition_count": 1, "isbn": ["2711744310", "9782711744312"]}
    assert score(record, one).accepted and score(record, one).isbn == ["2711744310", "9782711744312"]
    several = dict(one, edition_count=3, isbn=["2711744310", "9782711744312", "9782804170707"])
    assert not score(record, several).accepted
    other_year = dict(one, publish_year=[1977])
    assert not score(record, other_year).accepted


def test_another_instalment_of_a_yearly_survey_is_not_a_match():
    assert numbers_agree("la philologie wallonne en 1955", "la philologie wallonne en 1964") is False
    assert numbers_agree("ernest mandel in resistance", "ernest mandel in resistance 1940 1945") is True
    assert numbers_agree("pro en contra vesalius", "pro en contra vesalius") is None
    assert numbers_agree("antwerp art after iconoclasm 1566-1585", "antwerp art after iconoclasm 15661585") is True
    record = _record(title="La philologie wallonne en 1955", pages=None)
    item = _item(title="La philologie wallonne en 1964", page=None)
    assert not accept(score(record, item))
    misprint = _record(title="Un Liégeois au siège de Rhodes de 1552")
    assert accept(score(misprint, _item(title="Un Liégeois au siège de Rhodes de 1522")))


def test_a_book_keeps_its_place_in_the_open_library_run_after_an_apply():
    from bhb.openlibrary import books

    looked_up = Record(id="bhb:1", source="print-straive", bgb_year=1980, type="book", title="Een boek", year=1980,
                       isbn=["9789000000001"], identifiers_from={"isbn": "openlibrary"})
    from_vabb = Record(id="bhb:2", source="vsmart", bgb_year=2010, type="book", title="Een ander boek", year=2010,
                       isbn=["9789000000002"], identifiers_from={"isbn": "vabb"})
    assert [record.id for record in books([looked_up, from_vabb])] == ["bhb:1"]


def test_the_plain_answer_is_used_when_the_journal_holds_no_match(monkeypatch):
    import bhb.identifiers as identifiers

    record = _record()
    record.source, record.journal_id = "print-straive", "issn:0772-4764"
    wrong = _item(title="Een heel ander artikel over iets anders", doi="10.1/wrong")
    right = _item()
    answers = {True: {"message": {"items": [wrong]}}, False: {"message": {"items": [right, wrong]}}}
    monkeypatch.setattr(identifiers, "fetch", lambda params, cache: answers["issn:" in params["filter"]])
    found = identifiers.candidates(record, None)["message"]["items"]
    assert [item["DOI"] for item in found] == ["10.1/wrong", right["DOI"]]
    assert best_match(record, {"message": {"items": found}}).accepted


def test_a_journal_is_looked_up_under_each_of_its_numbers(monkeypatch):
    import bhb.identifiers as identifiers

    record = _record()
    record.source, record.journal_id = "print-straive", "issn:0770-0822"
    monkeypatch.setattr(identifiers, "_journal_groups", lambda path: {"issn:0770-0822": ["0770-0822", "0774-286X"]})
    asked = []
    monkeypatch.setattr(identifiers, "_cached", lambda params, cache: asked.append(params["filter"]) or None)
    identifiers.candidates(record, None, offline=True)
    assert [f.rsplit(",", 1)[-1] for f in asked] == ["issn:0770-0822", "issn:0774-286X", "until-pub-date:2018"]


def test_a_year_the_parser_took_from_the_title_still_counts():
    record = _record(title="La philologie Wallonne en", pages=None)
    record.printed = "Legros (E.). La philologie Wallonne en 1953. B. Comm. R. Toponymie et Dialectologie, XXVIII, 54."
    assert not accept(score(record, _item(title="La Philologie wallonne en 1952", page=None)))
    assert accept(score(record, _item(title="La Philologie wallonne en 1953", page=None)))


def test_vabb_finds_an_article_whose_subtitle_it_joins_to_the_title():
    from bhb.vabb import Index, Publication, match

    def pub(pid, title):
        return Publication(id=pid, type="article", title=title, year=2013, families=["Hogenbirk", "Kestemont"],
                           container="Tijdschrift voor Nederlandsche taal- en letterkunde", pages="246-273")

    pubs = {"c:1": pub("c:1", "Het werk van een klerk : een stylometrische verkenning van het auteurschap achter 'Der ystorien bloeme'")}
    pubs.update({f"c:{n}": pub(f"c:{n}", f"Leven en werk {n}") for n in range(2, 9)})
    record = _record(title="Het werk van een klerk", subtitle="Een stylometrische verkenning van het auteurschap achter Der ystorien bloeme",
                     family="Hogenbirk", pages="246-273", year=2013)
    found, _ = match(record, Index(pubs))
    assert found.accepted and found.their_title.startswith("Het werk van een klerk")


def test_an_orcid_comes_from_openalex_and_goes_to_the_same_full_name(tmp_path, monkeypatch):
    import io
    import json as json_
    import urllib.request

    from bhb.identifiers import orcids

    matched = _record(title="Een artikel", family="Deploige", year=2010)
    matched.persons[0].given, matched.doi = "Jeroen", "10.1484/j.rhe.3.232"
    other = _record(title="Een ander artikel", family="Deploige", year=2012)
    other.persons[0].given = "Jeroen"
    older = _record(title="Een oud artikel", family="Deploige", year=1995)
    older.persons[0].given = "Jeroen"
    # A namesake long before (more than CAREER_YEARS before the first entry with the iD) does not get it.
    namesake = _record(title="Een heel oud artikel", family="Deploige", year=1950)
    namesake.persons[0].given = "Jeroen"
    initials = _record(title="Nog een artikel", family="Deploige", year=2011)
    initials.persons[0].given = "J."
    answer = {"results": [{"doi": "https://doi.org/10.1484/j.rhe.3.232", "authorships": [
        {"raw_author_name": "Bas Diemel", "author": {"orcid": None}},
        {"raw_author_name": "Jeroen Deploige", "author": {"orcid": "https://orcid.org/0000-0001-2345-6789"}}]}]}
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=60: io.BytesIO(json_.dumps(answer).encode()))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    orcids([matched, other, older, namesake, initials], tmp_path)
    assert (matched.persons[0].orcid, matched.persons[0].orcid_from) == ("0000-0001-2345-6789", "openalex")
    assert (other.persons[0].orcid, other.persons[0].orcid_from) == ("0000-0001-2345-6789", "name")
    # Before 2000 within a career (Mike, 9 Nov 2026), not beyond it; initials never.
    assert (older.persons[0].orcid, older.persons[0].orcid_from) == ("0000-0001-2345-6789", "name")
    assert namesake.persons[0].orcid is None and initials.persons[0].orcid is None

    # An editor of a chapter's volume gets it by the same rule (Vanderputten edits a volume without writing in it).
    from bhb.model import Host, Person

    chapter = _record(title="Een hoofdstuk", family="Simons", year=2011)
    chapter.host = Host(title="Een bundel", id=None, editors=[Person(family="Deploige", given="Jeroen", role="editor")])
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=60: io.BytesIO(json_.dumps(answer).encode()))
    orcids([matched, chapter], tmp_path)
    assert (chapter.host.editors[0].orcid, chapter.host.editors[0].orcid_from) == ("0000-0001-2345-6789", "name")


def test_an_orcid_from_the_registry_also_reaches_entries_before_2000(tmp_path, monkeypatch):
    # Mike, 10 Nov 2026: Deploige's iD, found in the registry, was missing from his entries of 1996–1999.
    import bhb.identifiers as identifiers

    later = [_record(title=f"Artikel {n}", family="Deploige", year=2005 + n) for n in range(2)]
    older = _record(title="Van memorabilia naar memoranda", family="Deploige", year=1999)
    for record in (*later, older):
        record.persons[0].given = "Jeroen"
    monkeypatch.setattr(identifiers, "_openalex_works", lambda *args, **kwargs: {})
    monkeypatch.setattr(identifiers, "registry_orcid", lambda family, given, cache: "0000-0002-0143-7138")
    identifiers.orcids([*later, older], tmp_path)
    assert later[0].persons[0].orcid_from == "registry"
    assert (older.persons[0].orcid, older.persons[0].orcid_from) == ("0000-0002-0143-7138", "name")


def test_the_registry_gives_an_orcid_only_for_one_belgian_namesake(tmp_path, monkeypatch):
    import io
    import json as json_
    import urllib.request

    from bhb.identifiers import registry_orcid

    rows = [{"orcid-id": "0000-0002-0143-7138", "given-names": "Jeroen", "family-names": "Deploige", "institution-name": ["Ghent University"]},
            {"orcid-id": "0009-0004-4876-2730", "given-names": "Jakob", "family-names": "Deploige", "institution-name": ["Ghent University"]}]
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=60: io.BytesIO(json_.dumps({"expanded-result": rows}).encode()))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    assert registry_orcid("Deploige", "Jeroen", tmp_path / "a") == "0000-0002-0143-7138"
    rows[1].update({"given-names": "Jeroen"})
    assert registry_orcid("Deploige", "Jeroen", tmp_path / "b") is None
    rows[1].update({"given-names": "Jakob"})
    rows[0].update({"institution-name": ["Utrecht University"]})
    assert registry_orcid("Deploige", "Jeroen", tmp_path / "c") is None


def test_the_online_issn_alone_places_a_candidate_in_the_journal(monkeypatch):
    import bhb.identifiers as identifiers

    record = _record()
    record.source, record.journal_id = "print-straive", "issn:0035-2381"
    record.host.title = "Rev. d'Hist. eccl."
    monkeypatch.setattr(identifiers, "_journal_groups", lambda path: {"issn:0035-2381": ["0035-2381", "2294-1088"]})
    item = _item()
    item["container-title"], item["ISSN"] = ["Revue d'Histoire Ecclésiastique"], ["22941088"]
    assert score(record, item)["container"] == 100.0


def test_the_journal_of_a_doi_wins_over_the_catalogues_volume_title():
    from bhb.identifiers import _journal_over_catalogue
    from bhb.model import Host, Provenance, Record

    record = Record(id="bhb:vs-1194667", source="vsmart", bgb_year=2013, type="chapter", title="Un article",
                    host=Host(id="bhb:vs-1", title="Écriture et art contemporain"),
                    provenance=Provenance(flags=["host-from-catalogue", "type-from-catalogue"]))
    assert _journal_over_catalogue(record, {"container-title": ["Textyles"]})
    assert record.host.title == "Textyles" and record.type == "article"
    assert "host-catalogue-differs" in record.provenance.flags
    same = Record(id="bhb:vs-2", source="vsmart", bgb_year=2013, type="article", title="Ander",
                  host=Host(id="bhb:vs-3", title="Tijdschrift voor Nederlandse Taal- en Letterkunde"),
                  provenance=Provenance(flags=["host-from-catalogue"]))
    assert not _journal_over_catalogue(same, {"container-title": ["Tijdschrift voor Nederlandse Taal- en Letterkunde"]})


def test_requests_keep_well_under_crossrefs_rate_limit_and_back_off_after_a_429(monkeypatch, capsys):
    import urllib.error

    from bhb import identifiers

    monkeypatch.setattr(identifiers, "INTERVAL", 1.05)
    monkeypatch.setattr(identifiers, "MARGIN", 1.5)
    monkeypatch.setattr(identifiers, "INTERVAL_MIN", 0.5)
    identifiers._pace({"x-rate-limit-limit": "3", "x-rate-limit-interval": "1s"})
    assert identifiers.INTERVAL == 0.5  # 1/3 × 1.5, never closer than half a second
    identifiers._pace({"x-rate-limit-limit": "1", "x-rate-limit-interval": "1s"})
    assert identifiers.INTERVAL == 1.5
    monkeypatch.setattr(identifiers, "MARGIN", 1.05)  # one request at a time: the public pool's old pace
    monkeypatch.setattr(identifiers, "INTERVAL_MIN", 0.0)
    identifiers._pace({"x-rate-limit-limit": "1", "x-rate-limit-interval": "1s"})
    assert identifiers.INTERVAL == 1.05
    error = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
    assert [identifiers._backoff(error, n) for n in range(5)] == [5, 10, 20, 40, 60]
    assert "429" in capsys.readouterr().out
    told = urllib.error.HTTPError("u", 429, "Too Many Requests", {"Retry-After": "30"}, None)
    assert identifiers._backoff(told, 0) == 30


def test_a_dropped_connection_is_asked_again(monkeypatch, tmp_path):
    import http.client
    import io
    import json as json_module

    from bhb import identifiers

    calls = []

    class Answer(io.BytesIO):
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=60):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise http.client.RemoteDisconnected("Remote end closed connection without response")
        return Answer(json_module.dumps({"message": {"items": []}}).encode())

    monkeypatch.setattr(identifiers.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(identifiers.time, "sleep", lambda seconds: None)
    assert identifiers.fetch({"query.bibliographic": "x"}, tmp_path) == {"message": {"items": []}}
    assert len(calls) == 2


def test_a_doi_set_by_hand_wins_and_needs_no_match(tmp_path, monkeypatch):
    import bhb.identifiers as identifiers
    from bhb.model import Provenance

    yante = Record(id="bhb:vs-1196384", source="vsmart", bgb_year=2011, type="chapter", year=2011,
                   title="Le commerce espagnol dans les Pays-Bas", persons=[Person(family="Yante")], provenance=Provenance())
    monkeypatch.setattr(identifiers, "load_identifiers_by_hand", lambda path=None: [
        {"id": yante.id, "doi": "https://doi.org/10.1484/J.PCEEB.3.307", "checked_by": "", "date": "", "note": ""}])
    counts = identifiers.apply_identifiers([yante], tmp_path, tmp_path)
    assert yante.doi == "10.1484/j.pceeb.3.307" and yante.identifiers_from["doi"] == "hand"
    assert counts["doi by hand"] == 1


def test_the_hand_file_parses():
    from bhb.identifiers import load_identifiers_by_hand

    rows = load_identifiers_by_hand()
    assert rows and all(row["id"].startswith("bhb:") and row["doi"].startswith("10.") for row in rows)


def test_three_429s_in_ten_minutes_end_a_crossref_run():
    import pytest

    from bhb import identifiers

    identifiers._seen_429.clear()
    identifiers._note_429(0)
    identifiers._note_429(100)
    identifiers._note_429(1000)  # the first two are more than ten minutes ago
    identifiers._note_429(1100)
    with pytest.raises(identifiers.Throttled):
        identifiers._note_429(1200)
    assert identifiers._seen_429 == []


def test_a_question_crossref_refuses_does_not_end_the_run(tmp_path, monkeypatch):
    import urllib.error

    from bhb import identifiers

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, None)

    monkeypatch.setattr(identifiers.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(identifiers, "INTERVAL", 0.0)
    params = {"query.bibliographic": "x", "filter": "from-pub-date:52,until-pub-date:54"}
    assert identifiers.fetch(params, tmp_path)["message"]["items"] == []
    assert len(list(tmp_path.glob("*.json"))) == 1  # not asked again


def test_a_year_of_two_digits_is_not_asked_as_a_date():
    from bhb.identifiers import query_params
    from bhb.model import Host, Person, Record

    record = Record(id="bhb:1953-1", source="print-straive", bgb_year=1953, type="article", title="Een titel over iets", year=53,
                    persons=[Person("Jansen", "J.", "author")], host=Host(title="Een tijdschrift"))
    assert query_params(record) is None
    record.year = 1953
    assert query_params(record)["filter"].startswith("from-pub-date:1952")
