"""The citation line composed from the fields (bhb display), and its coverage of the printed line."""

from bhb.display import SHOW_FROM, apply_display, compose, coverage, report, shown, supplied, words
from bhb.model import Host, Person, Publisher, Record, Series


def _record(**fields) -> Record:
    return Record(id=fields.pop("id", "bhb:1975-25386"), source=fields.pop("source", "print-straive"), bgb_year=1975, **fields)


def test_an_ibid_article_names_its_journal():
    # Luc François's example: "Ibid., pp. 263–269" read away from the line before it.
    record = _record(
        type="article",
        printed="Sertyn (M.). Socialistisch aktivisme of aktivistisch socialisme. Ibid., pp. 263–269.",
        title="Socialistisch aktivisme of aktivistisch socialisme",
        persons=[Person(family="Sertyn", given="M.")],
        host=Host(title="Handelingen van de Geschiedkundige Kring", year="1975", pages="263–269"),
    )
    line = compose(record)
    assert line == "Sertyn (M.). Socialistisch aktivisme of aktivistisch socialisme. Handelingen van de Geschiedkundige Kring, 1975, pp. 263–269."
    # The journal and the year are supplied for "Ibid.": not counted as invented.
    assert coverage(record.printed, line, supplied(record)) == 1.0
    assert coverage(record.printed, line) < SHOW_FROM


def test_a_two_digit_year_is_written_out_and_counts():
    # "Mons, 51, 78 p." in the 1952 volume.
    record = _record(
        id="bhb:1952-3935",
        type="book",
        printed="Robert (R.). L’Athénée royal de Mons 1545–1950. Mons, 51, 78 p.",
        title="L’Athénée royal de Mons 1545–1950",
        persons=[Person(family="Robert", given="R.")],
        publisher=Publisher(place="Mons"),
        year=1951,
        extent="78 p.",
    )
    line = compose(record)
    assert line == "Robert (R.). L’Athénée royal de Mons 1545–1950. Mons, 1951, 78 p."
    assert coverage(record.printed, line) == 1.0
    # The parser kept the place as the note: it goes back before the year.
    record.publisher, record.note = None, "Mons"
    assert compose(record) == "Robert (R.). L’Athénée royal de Mons 1545–1950. Mons, 1951, 78 p."
    record.note = "Histoire de l’athénée"
    assert compose(record).endswith("1951, 78 p. — Histoire de l’athénée.")


def test_a_chapter_names_its_book_editors_and_imprint():
    record = _record(
        type="chapter",
        printed="Lecuppre (Gilles). Conclusions. In : Billoré (Maîté), Lecuppre (Gilles) (dir.). Martyrs politiques. Rennes, PUR, 2019, pp. 259-274.",
        title="Conclusions",
        persons=[Person(family="Lecuppre", given="Gilles")],
        host=Host(
            title="Martyrs politiques",
            year="2019",
            pages="259-274",
            editors=[Person(family="Billoré", given="Maîté", role="editor"), Person(family="Lecuppre", given="Gilles", role="editor")],
            publisher=Publisher(place="Rennes", name="PUR"),
        ),
    )
    line = compose(record)
    assert line == "Lecuppre (Gilles). Conclusions. In: Billoré (Maîté), Lecuppre (Gilles) (dir.), Martyrs politiques. Rennes, PUR, 2019, pp. 259-274."
    assert coverage(record.printed, line) == 1.0
    # Without the book's editors in the fields, they are taken as printed between "In :" and the book's title, and a
    # manuscript keeps the chapter's imprint on the entry.
    record.host.editors = []
    record.publisher, record.host.publisher = record.host.publisher, None
    line = compose(record)
    assert line == "Lecuppre (Gilles). Conclusions. In: Billoré (Maîté), Lecuppre (Gilles) (dir.), Martyrs politiques. Rennes, PUR, 2019, pp. 259-274."
    assert coverage(record.printed, line) == 1.0


def test_editors_are_taken_from_the_printed_line_only_when_it_holds_names():
    from bhb.display import editors_before_host

    printed = "X (Y). T. In : de Laveleye (Bérengère), Paredes (Cecilia) (coord.). Le Martyre. Bruxelles, 2020."
    assert editors_before_host(printed, "Le Martyre") == "de Laveleye (Bérengère), Paredes (Cecilia) (coord.)"
    assert editors_before_host("X (Y). T. In : Actes du colloque de Liège. Le Martyre.", "Le Martyre") == ""
    assert editors_before_host("X (Y). T. Le Martyre.", "Le Martyre") == ""


def test_editors_lead_when_there_are_no_authors_and_a_series_follows():
    record = _record(
        type="book",
        title="Chinoiseries",
        persons=[Person(family="Frankignoul", given="Daniel J.", role="compiler"), Person(family="Heerbrant", given="Jean-Paul", role="compiler")],
        publisher=Publisher(place="Woluwe-Saint-Lambert", name="Centre Albert Marinus asbl"),
        year=2009,
        extent="177 p.",
        series=Series(title="Cahiers", number="3"),
    )
    assert compose(record) == "Frankignoul (Daniel J.) & Heerbrant (Jean-Paul) (eds.). Chinoiseries. Woluwe-Saint-Lambert, Centre Albert Marinus asbl, 2009, 177 p. (Cahiers, 3)"


def test_a_mis_parsed_imprint_is_left_out():
    # A volume number taken for a place, a bracket for a publisher.
    record = _record(type="book", title="Vlaanderen", publisher=Publisher(place="XXXI", name="["), year=1982)
    assert compose(record) == "Vlaanderen. 1982."


def test_the_translated_title_and_a_note_are_kept():
    record = _record(
        type="article",
        title="De stadsfinanciën",
        title_translated="Les finances communales",
        persons=[Person(family="Blockmans", given="Frans")],
        host=Host(title="Antwerpen in de XVIIIᵉ eeuw", year="1952", pages="46–63"),
        note="18ᵉ s.",
    )
    printed = "Blockmans (Frans). De stadsfinanciën. [Les finances communales]. Antwerpen in de XVIIIᵉ eeuw, 52, p. 46–63. — 18ᵉ s."
    line = compose(record)
    assert line == "Blockmans (Frans). De stadsfinanciën [Les finances communales]. Antwerpen in de XVIIIᵉ eeuw, 1952, pp. 46–63. — 18ᵉ s."
    assert coverage(printed, line) == 1.0
    # A translation already in the title is not repeated.
    record.title, record.title_translated = "[Aanwinsten :] De statuten", "Aanwinsten"
    assert compose(record).startswith("Blockmans (Frans). [Aanwinsten :] De statuten. Antwerpen")


def test_coverage_leaves_out_style_words_links_and_cross_references():
    assert words("Ibid., pp. 12–14. Cfr. n° 1234. DOI: https://doi.org/10.1484/J.ABC.5.1") == ["12", "14"]
    assert coverage("", "anything") == 1.0
    assert words("Firenze, Olschki, 51, 8°, 12 p.") == ["firenze", "olschki", "51", "12"]
    # Two entries printed as one: the second's words are not in the first's fields.
    glued = "Dupont (M.). La révolution pénale. Rec. Soc. J. Bodin, LVII, 1989, pp. 95–132. Ingber (H.). A propos de la coutume. Ibid., pp. 263–265."
    assert coverage(glued, "Dupont (M.). La révolution pénale. Rec. Soc. J. Bodin, LVII, 1989, pp. 95–132.") < 0.7


def test_apply_shows_only_lines_that_hold_the_printed_one():
    good = _record(
        id="bhb:1952-3935",
        type="book",
        printed="Robert (R.). L’Athénée royal de Mons 1545–1950. Mons, 51, 78 p.",
        title="L’Athénée royal de Mons 1545–1950",
        persons=[Person(family="Robert", given="R.")],
        publisher=Publisher(place="Mons"),
        year=1951,
        extent="78 p.",
    )
    poor = _record(id="bhb:1952-1", type="book", printed="Robert (R.). Een titel. Brussel, Lebeer, 1951, 78 p.", title="Een titel")
    stub = _record(id="bhb:1952-2", role="cross-listing", title="x")
    # A line that still begins with "Id." is no more readable than the printed one.
    leaning = _record(id="bhb:1981-35605", type="book", printed="Id. 1980. Brussel, 1980.", title="Id. 1980", publisher=Publisher(place="Brussel"), year=1980)
    counts = apply_display([good, poor, stub, leaning])
    assert counts == {"entries": 3, "shown": 1, "printed kept": 2}
    assert leaning.composed_coverage == 0.0
    assert shown(good) and not shown(poor)
    assert good.composed_coverage == 1.0 and stub.composed is None
    assert "| print-straive | book |" not in report([good, poor])  # fewer than 200 entries: only the totals
    assert "| all | 2 | 50% |" in report([good, poor])


def test_a_two_digit_year_kept_as_the_issue_gives_way_to_the_year():
    record = _record(
        id="bhb:1952-3677",
        type="article",
        printed="Peutenaan (Jules). Documentation, Archives verviétoises, X, 52, p. 436–38.",
        title="Documentation",
        persons=[Person(family="Peutenaan", given="Jules")],
        host=Host(title="Archives verviétoises", volume="X", issue="52", year="1952", pages="436–38"),
    )
    line = compose(record)
    assert line == "Peutenaan (Jules). Documentation. Archives verviétoises, X, 1952, pp. 436–38."
    assert coverage(record.printed, line, supplied(record)) == 1.0


def test_a_repeated_or_invented_part_counts_against_the_line():
    # A subtitle cut from the journal's name was shown twice (bhb:1952-2748); it is left out.
    record = _record(
        type="article",
        printed="Lindemans (Jan). Alexis Verbouwe. Eig. Sch. en Brab., XXXV, 52, pp. 209–214.",
        title="Alexis Verbouwe",
        subtitle="Eig. Sch. en Brab., XXXV",
        persons=[Person(family="Lindemans", given="Jan")],
        host=Host(title="Eig. Sch. en Brab.", volume="XXXV", year="1952", pages="209–214"),
    )
    assert compose(record) == "Lindemans (Jan). Alexis Verbouwe. Eig. Sch. en Brab., XXXV, 1952, pp. 209–214."
    # Words the printed line does not have lower the score as much as words it lacks.
    printed = "Smet (A.). Een titel. Gent, 1960."
    assert coverage(printed, "Smet (A.). Een titel. Een titel. Gent, 1960.") < SHOW_FROM
    assert coverage(printed, "Smet (A.). Een titel. Gent, 1960.") == 1.0


def test_a_catalogue_line_may_name_the_journal_in_full():
    record = _record(
        id="bhb:vs-1168271",
        source="vsmart",
        type="article",
        printed="Bonneure (Fernand). Desclée De Brouwer: Terugblik bij een inventaris. In: Biekorf, 109, 2009, 2, p. 154-159.",
        title="Desclée De Brouwer: Terugblik bij een inventaris",
        persons=[Person(family="Bonneure", given="Fernand")],
        host=Host(title="Biekorf", subtitle="West-Vlaams Archief voor Geschiedenis", volume="109", issue="2", year="2009", pages="154-159"),
    )
    line = compose(record)
    assert line.endswith("Biekorf: West-Vlaams Archief voor Geschiedenis, 109, 2, 2009, pp. 154-159.")
    assert coverage(record.printed, line, supplied(record)) == 1.0
    # The same words in a printed volume's line, which named the journal itself, count against it.
    record.source = "print-pdf"
    assert coverage(record.printed, line, supplied(record)) < SHOW_FROM


def test_a_journal_missing_from_the_export_is_not_named():
    record = _record(
        id="bhb:vs-1191434",
        source="vsmart",
        type="article",
        printed="Smet (A.). Een titel. In: [host record not exported], 12, 2010, p. 3-9.",
        title="Een titel",
        persons=[Person(family="Smet", given="A.")],
        host=Host(title="[host record not exported]", volume="12", year="2010", pages="3-9"),
    )
    assert compose(record) == "Smet (A.). Een titel. 12, 2010, pp. 3-9."


def test_the_sample_of_26_december_reads_as_printed():
    # A DOI or an occasion the manuscripts print in square brackets is not a translation of the title: it goes last.
    doi = _record(
        id="bhb:2020-m586761ef52", source="manuscript", type="article",
        printed="Dobbels (Jelena). The General Contractor. Aedificare, 2019, 5, pp. 155-172 [DOI : https://doi.org/10.1/x].",
        title="The General Contractor", title_translated="DOI : https://doi.org/10.1/x",
        persons=[Person(family="Dobbels", given="Jelena")],
        host=Host(title="Aedificare", issue="5", year="2019", pages="155-172"),
    )
    assert compose(doi) == "Dobbels (Jelena). The General Contractor. Aedificare, 5, 2019, pp. 155-172 [DOI : https://doi.org/10.1/x]."
    # The role printed after the names stays, though the parse made them authors; two publishers keep their places.
    book = _record(
        id="bhb:2016-p1041", source="print-pdf", type="book",
        printed="Ceuppens (Bambi), Baloji (Sammy) (eds.). Congo art works. Tervuren, RMCA; Brussels, Racine, 2016, 185 p.",
        title="Congo art works",
        persons=[Person(family="Ceuppens", given="Bambi"), Person(family="Baloji", given="Sammy")],
        publisher=Publisher(place="Tervuren; Brussels", name="RMCA; Racine"), year=2016, extent="185 p.",
    )
    assert compose(book) == "Ceuppens (Bambi) & Baloji (Sammy) (eds.). Congo art works. Tervuren, RMCA; Brussels, Racine, 2016, 185 p."
    # An initial without its stop, columns instead of pages, and a title ending in a question mark.
    record = _record(
        type="chapter",
        printed="Massaut (J). Humanisme? Dictionnaire de spiritualité, VII, Paris, 1969, col. 1006–1028.",
        title="Humanisme?", persons=[Person(family="Massaut", given="J")],
        host=Host(title="Dictionnaire de spiritualité", volume="VII", year="1969", pages="col. 1006–1028", publisher=Publisher(place="Paris")),
    )
    assert compose(record) == "Massaut (J.). Humanisme? In: Dictionnaire de spiritualité, VII. Paris, 1969, col. 1006–1028."
    # A year in two digits kept as both year and issue is written out once; a year read from a title is left out.
    short = _record(
        id="bhb:1952-3544", type="article", printed="Hoyoux (J.). Van Thienen. B. Inst. Hist. Belge Rome, XXVII, 52, p. 123–132.",
        title="Van Thienen", persons=[Person(family="Hoyoux", given="J.")], year=1952,
        host=Host(title="B. Inst. Hist. Belge Rome", volume="XXVII", issue="52", year="52", pages="123–132"),
    )
    assert compose(short) == "Hoyoux (J.). Van Thienen. B. Inst. Hist. Belge Rome, XXVII, 1952, pp. 123–132."
    old = _record(type="book", printed="X (Y.). Le 12 décembre 1557. Bruxelles, Timperman.", title="Le 12 décembre 1557",
                  persons=[Person(family="X", given="Y.")], publisher=Publisher(place="Bruxelles", name="Timperman"), year=1557)
    assert compose(old) == "X (Y.). Le 12 décembre 1557. Bruxelles, Timperman."
    # The book's editors as printed keep their printed role.
    chapter = _record(
        type="chapter", printed="A (B.). T. In: Velle (Karel), Herrebout (Els) (red.). Liber amicorum. pp. 33-41.",
        title="T", persons=[Person(family="A", given="B.")],
        host=Host(title="Liber amicorum", pages="33-41", editors=[Person(family="Velle", given="Karel", role="editor"), Person(family="Herrebout", given="Els", role="editor")]),
    )
    assert "In: Velle (Karel), Herrebout (Els) (red.), Liber amicorum." in compose(chapter)


def test_a_year_from_the_book_title_and_a_journal_continued_are_left_out():
    # The book a "Cfr n°" points to, whose year the parse read from its title ("1914- 1918").
    chapter = _record(
        id="bhb:2015-112782", source="print-pdf", type="chapter",
        printed="Brosens (Griet). Les soldats. In : Ndaywel (Isidore) (dir.). Le Congo belge 1914- 1918. pp. 217-220 [Cfr n° 109823]",
        title="Les soldats", persons=[Person(family="Brosens", given="Griet")], year=1918,
        host=Host(title="Le Congo belge 1914- 1918", id="bhb:2015-109823", pages="217-220", publisher=Publisher(place="Paris", name="L'Harmattan")),
    )
    assert "Paris, L'Harmattan, pp. 217-220" in compose(chapter)
    article = _record(
        id="bhb:vs-1", source="vsmart", type="article", printed="K (N.). Muziek. In: Ons Erfdeel, 57, 2014, 3, p. 32-39.",
        title="Muziek", persons=[Person(family="K", given="N.")], year=2014,
        host=Host(title="Ons Erfdeel: Tijdschrift [voortgezet als = continué par] Vlaams-Nederlands Cultureel Tijdschrift", volume="57", issue="3", year="2014", pages="32-39"),
    )
    assert compose(article) == "K (N.). Muziek. Ons Erfdeel: Tijdschrift, 57, 3, 2014, pp. 32-39."
    book = _record(type="book", printed="V (A.). Groepen. Bruxelles, CRISP, 1997, 27 p. (Dossiers du CRISP 47)", title="Groepen",
                   persons=[Person(family="V", given="A.")], publisher=Publisher(place="Bruxelles", name="CRISP"), year=1997,
                   extent="27 p.", series=Series(title="Dossiers du CRISP", number="47)"))
    assert compose(book).endswith("27 p. (Dossiers du CRISP, 47)")


def test_a_catalogue_line_counts_its_journal_continued_and_series_as_supplied():
    record = _record(
        id="bhb:vs-2", source="vsmart", type="article",
        printed="S (R.). De affaire. In: BMGN - Bijdragen [voortgezet als = continué par] BMGN : Review, 124, 2009, 1, p. 3-29.",
        title="De affaire", persons=[Person(family="S", given="R.")], year=2009,
        host=Host(title="BMGN - Bijdragen [voortgezet als = continué par] BMGN : Review", volume="124", issue="1", year="2009", pages="3-29"),
    )
    line = compose(record)
    assert line == "S (R.). De affaire. BMGN - Bijdragen, 124, 1, 2009, pp. 3-29."
    assert coverage(record.printed, line, supplied(record)) == 1.0
    book = _record(id="bhb:vs-3", source="vsmart", type="book", printed="D (J.). Inventaris. Brussel, ARA, 2009, 108 p.", title="Inventaris",
                   persons=[Person(family="D", given="J.")], publisher=Publisher(place="Brussel", name="ARA"), year=2009, extent="108 p.",
                   series=Series(title="Inventarissen", number="173"))
    assert coverage(book.printed, compose(book), supplied(book)) == 1.0


def test_two_short_years_are_written_out_and_a_page_count_keeps_its_mark():
    # "Calmphoutania, VI, 53–54" in the 1953 volume: two years in two digits, kept as the issue, no year of its own.
    span = _record(
        id="bhb:1953-4305", type="article", printed="Laenens (Ch.). Hoe kwam. Calmphoutania, VI, 53–54, pp. 56–61.",
        title="Hoe kwam", persons=[Person(family="Laenens", given="Ch.")],
        host=Host(title="Calmphoutania", volume="VI", issue="53–54", pages="56–61"),
    )
    span.bgb_year = 1953
    line = compose(span)
    assert line == "Laenens (Ch.). Hoe kwam. Calmphoutania, VI, 1953–1954, pp. 56–61."
    assert coverage(span.printed, line, supplied(span)) == 1.0
    # A number that is not two years near the volume's stays as printed.
    span.bgb_year = 1975
    assert "VI, 53–54, pp. 56–61" in compose(span)
    # "16 pp." is a count of pages, not "p. 16 pp.".
    count = _record(
        id="bhb:1953-4668", type="article", printed="D (A.). Les ports. Communication, VII, 53, 16 pp.", title="Les ports",
        persons=[Person(family="D", given="A.")], year=1953,
        host=Host(title="Communication", volume="VII", issue="53", year="1953", pages="16 pp."),
    )
    assert compose(count) == "D (A.). Les ports. Communication, VII, 1953, 16 pp."


def test_two_short_years_as_the_year_or_beside_it_are_written_once():
    record = _record(
        id="bhb:1952-2985", type="article", printed="M (J.). Les Croisiers. Publ. Limbourg, LXXXVI–LXXXVII, 50–51, pp. 187–245.",
        title="Les Croisiers", persons=[Person(family="M", given="J.")], year=1950,
        host=Host(title="Publ. Limbourg", volume="LXXXVI–LXXXVII", issue="50–51", year="1950–1951", pages="187–245"),
    )
    record.bgb_year = 1952
    assert compose(record) == "M (J.). Les Croisiers. Publ. Limbourg, LXXXVI–LXXXVII, 1950–1951, pp. 187–245."
    record.host = Host(title="Publ. Limbourg", volume="CXLIV–CXLV", issue="46–47", year="46–47", pages="44–62")
    assert compose(record) == "M (J.). Les Croisiers. Publ. Limbourg, CXLIV–CXLV, 1946–1947, pp. 44–62."
    record.host = Host(title="Archives", volume="X", year="1952", pages="12 p., hors-texte")
    assert compose(record).endswith("Archives, X, 1952, 12 p., hors-texte.")
