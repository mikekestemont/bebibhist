"""The citation line rebuilt from the parsed fields, and how much of the printed line it accounts for.

The site showed each entry as printed, with fixes made on the page: an "Ibid." line ("Ibid., pp. 263–269") or a
1950s imprint ("Mons, 51") cannot be read away from its place in the volume (Luc François, 24 Dec 2026). The line
composed here names the journal, the book and the full year from the fields, in one style for every source. The
printed text stays in the record (``printed``) and on the site, as printed.

A field the parser got wrong would be shown in the composed line as if it were printed. So each line gets a
coverage: the share of the printed line's words that the composed line holds. The site shows the composed line only
from ``SHOW_FROM`` and the printed one below it; under that, the printed line as before. An entry whose fields
leave out part of the line (a book's editors, an imprint, two entries printed as one) falls below it.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable

from bhb.model import Host, Person, Publisher, Record

# The share of the printed line's words the composed line must hold to be shown (see build/display_report.md).
SHOW_FROM = 0.95

# Roles that stand before the title. Editors stand there only when the entry has no authors.
_AUTHORS = {"author", None, ""}
_EDITORS = {"editor", "compiler", "director"}

# Words of the printed line that the composed line need not repeat: references to the line before ("Ibid.", "Id."),
# the abbreviations of the style ("pp.", "s.l.n.d.", "éd.") and the cross-references to the printed volume, which the
# site leaves out too (``presentCitation`` in site/src/lib/search.ts).
_STYLE_WORDS = frozenset(
    "ibid ibidem id idem eadem in pp p s l n d sl nd sn snd ed eds ed red dir dirs reds".split()
)
_CROSS_REF = re.compile(
    r"\s*\[?\s*(?:cfr|voir|zie)\.?\s+n(?:°|º|o|r)\.?\s*(?:\d{2,6}(?:\s*(?:bis|ter|quater))?"
    r"(?:\s*[,;]\s*|\s+(?:et|en|and)\s+)?)+\]?",
    re.IGNORECASE,
)
_LINK = re.compile(r"\[?\s*(?:doi\s*:?\s*)?(?:https?://\S+|10\.\d{4,9}/\S+)\s*\]?", re.IGNORECASE)
_ROMAN = re.compile(r"^[IVXLCDM]+$")
# A book's format as the old volumes print it ("8°", "in-4°"), which the fields do not keep.
# The later titles the catalogue appends to a journal's ("[voortgezet als = continué par] BMGN : The Low Countries
# Historical Review"), up to the next comma: the composed line leaves them out.
_CONTINUED = re.compile(r"\s*\[(?:voortgezet als|nadien|continué par|suite)\b[^\]]*\][^,\[]*", re.IGNORECASE)
_FORMAT = re.compile(r"(?<!\w)(?:in-?)?\d{1,2}\s*[°º](?!\w)", re.IGNORECASE)


def _fold(text: str) -> str:
    """Lower case without accents; every other character stays, so "12–14" is two numbers."""
    return "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)).lower()


def words(text: str | None) -> list[str]:
    """The words of a line as the coverage counts them: folded, two characters or more, without style words."""
    if not text:
        return []
    text = _FORMAT.sub(" ", _LINK.sub(" ", _CROSS_REF.sub(" ", _CONTINUED.sub(" ", text))))
    return [word for word in re.findall(r"[^\W_]+", _fold(text)) if len(word) > 1 and word not in _STYLE_WORDS]


def _name(person: Person) -> str:
    given = (person.given or "").strip()
    # An initial that lost its stop in the parse ("Bolckmans (J)", "Viaene (A )").
    if re.fullmatch(r"[^\W\d_]", given):
        given += "."
    return f"{person.family} ({given})" if given else person.family


def _names(people: Iterable[Person]) -> str:
    names = [_name(person) for person in people if person.family]
    if len(names) < 2:
        return names[0] if names else ""
    return f"{', '.join(names[:-1])} & {names[-1]}"


def _editors(people: list[Person]) -> str:
    names = _names(people)
    return f"{names} ({'eds.' if len(people) > 1 else 'ed.'})" if names else ""


def _clean(value: str | None) -> str:
    """A field without the stops and commas it was cut with, and nothing when it holds no letter or digit."""
    value = (value or "").strip().strip(",;:").strip()
    return value if re.search(r"[^\W_]", value) else ""


def _publisher(publisher: Publisher | None) -> list[str]:
    """Place and name; a place that is a volume number ("XXXI", "IX") or a name without letters was mis-parsed."""
    if not publisher:
        return []
    place = _clean(publisher.place)
    name = _clean(publisher.name)
    if _ROMAN.match(place) or place.isdigit():
        place = ""
    if not re.search(r"[^\W\d_]", name):
        name = ""
    # Two publishers kept as "Tervuren; Brussels" and "Museum; Racine": each place goes back to its own publisher.
    places, names = place.split("; "), name.split("; ")
    if len(places) > 1 and len(places) == len(names):
        return ["; ".join(f"{one}, {two}" for one, two in zip(places, names))]
    return [part for part in (place, name) if part]


def _pages(pages: str | None) -> str:
    pages = _clean(pages)
    if not pages:
        return ""
    # Already marked: "pp. 5–8", "col. 1006", or a count of pages ("16 pp.", "78 p.").
    if re.match(r"(?i)^(pp?\.|s\.\s?p\.|col\.|kol\.|sp\.|f\.|fol\.)", pages) or re.search(r"(?i)\d\s*pp?\.(?!\w)", pages):
        return pages
    return f"pp. {pages}" if re.search(r"\d\s*[-–—]\s*\d", pages) else f"p. {pages}"


def _year(record: Record, host: Host | None) -> str:
    year = _clean(str((host.year if host else None) or record.year or ""))
    # A year printed in two digits ("XXVII, 52") is written out when the entry's year ends in them, and two of them
    # ("46–47") when the volume is of those years.
    if re.fullmatch(r"\d\d", year) and record.year and str(record.year).endswith(year):
        year = str(record.year)
    year = _short_years(year, record.bgb_year) or year
    # A year read from a title ("le 12 décembre 1557", "1914- 1918") is not the year of publication: one that the
    # printed line does not have and a title does is left out.
    if re.fullmatch(r"\d{4}", year):
        titles = [title for title in (record.title, record.subtitle, host.title if host else None) if title]
        rest = record.printed or ""
        for title in titles:
            rest = rest.replace(title, " ")
        if int(year) < 1700 or (any(year in title for title in titles) and year not in rest):
            return ""
    return year


def _short_years(value: str, volume_year: int | None) -> str:
    """ "53–54" as "1953–1954", when the volume of the Bibliography is of those years (within three)."""
    found = re.fullmatch(r"(\d\d)\s*([-–])\s*(\d\d)", value or "")
    if not found or not volume_year or volume_year >= 2000:
        return ""
    first, last = 1900 + int(found.group(1)), 1900 + int(found.group(3))
    if not (first <= last <= first + 2 and abs(volume_year - first) <= 6):
        return ""
    return f"{first}{found.group(2)}{last}"


def _sentence(parts: Iterable[str]) -> str:
    return ", ".join(part for part in parts if part)


def _title(record: Record) -> str:
    title = _clean(record.title)
    subtitle = _clean(record.subtitle)
    host = _fold(_host_title(record.host)) if record.host else ""
    # A subtitle that repeats the journal was cut from the wrong place.
    if subtitle and host and host in _fold(subtitle):
        subtitle = ""
    if subtitle and subtitle not in title:
        title = f"{title}: {subtitle}" if title else subtitle
    translated = _translation(record)
    if translated and _fold(translated) not in _fold(title):
        title = f"{title} [{translated}]"
    return title


def _translation(record: Record) -> str:
    """The bracketed translation of the title, as the volumes of 1952–1992 print it. The manuscripts put other things
    between square brackets (an occasion, a DOI), which the parser may keep in this field: those go to the end."""
    translated = _clean(record.title_translated)
    if record.source == "manuscript" or re.match(r"(?i)(doi|url|isbn|https?:)", translated):
        return ""
    return translated


def _bracketed_note(record: Record) -> str:
    """What the manuscripts print between square brackets after the entry, when the parser kept it as a translation."""
    translated = _clean(record.title_translated)
    return "" if not translated or _translation(record) else f"[{translated}]"


# A role printed after the names ("(eds.)", "(dir.)", "(red.)", "(Hrsg.)"), which the parse may have left out.
_ROLE = re.compile(r"\((?:eds?|éds?|dir|red|hrsg|coord|comp|samenst)\.?\)\s*\.?\s*$", re.IGNORECASE)


def _printed_role(record: Record) -> str:
    """The role printed after the first names of the line, before the title."""
    title = _clean(record.title)
    if not record.printed or not title or title not in record.printed:
        return ""
    found = _ROLE.search(record.printed[: record.printed.index(title)].rstrip())
    return found.group(0).strip().rstrip(".").strip() if found else ""


# The export's placeholder for a journal or book whose record it lacks (bhb/merge.py): no title to show.
HOST_MISSING = "[host record not exported]"


def _host_title(host: Host) -> str:
    title = "" if host.title == HOST_MISSING else _clean(host.title)
    # The catalogue appends a journal's later titles ("[voortgezet als = continué par] …", "[nadien] …").
    title = _CONTINUED.sub("", title).strip()
    subtitle = _CONTINUED.sub("", _clean(host.subtitle)).strip()
    return f"{title}: {subtitle}" if subtitle and subtitle not in title else title


def editors_before_host(printed: str | None, host_title: str | None) -> str:
    """The book's editors as printed between "In:" and its title ("In : Doyen (Jean-Marc), Morrisson (Cécile)
    (dir.). Mélanges …"), for a chapter whose fields lack them; nothing unless that stretch is names only."""
    title = _clean(host_title)
    if not printed or not title:
        return ""
    found = re.search(r"\bIn\s?:\s*", printed)
    if not found:
        return ""
    after = printed[found.end():]
    at = after.find(title)
    if at <= 0:
        return ""
    lead = after[:at].strip().rstrip(".").strip()
    # Names "Family (Given)", each perhaps with its role in brackets, joined by commas, "&", "et" or "en".
    name = r"[^\W\d_][^(),.&]{0,60}\([^()]{1,60}\)(?:\s*\([^()]{1,60}\))*"
    if not re.fullmatch(rf"{name}(?:\s*(?:,|&|\bet\b|\ben\b|\band\b)\s*{name})*", lead):
        return ""
    return lead


def note_is_place(record: Record) -> bool:
    """Whether the note is a place the printed line names just before the year ("Mons, 51")."""
    note = _clean(record.note)
    return bool(
        note and len(note.split()) <= 3 and record.printed
        and re.search(rf"(?<![^\s.]){re.escape(note)},\s*(?:\d{{2}}|1\d{{3}}|20\d\d)\b", record.printed)
    )


# A line that still leans on the one before it ("Id.", "Ibid.") cannot be read on its own.
_LEANS = re.compile(r"^\s*(?:id|idem|eadem|ibid|ibidem)\b\.?", re.IGNORECASE)


def compose(record: Record) -> str:
    """The entry as one line from its fields: people, title, then its journal, its book or its imprint."""
    authors = [person for person in record.persons if person.role in _AUTHORS]
    editors = [person for person in record.persons if person.role in _EDITORS]
    role = _printed_role(record)
    if authors:
        lead = f"{_names(authors)} {role}" if role else _names(authors)
    elif editors:
        lead = f"{_names(editors)} {role}" if role else _editors(editors)
    else:
        lead = "; ".join(_clean(name) for name in record.corporate if _clean(name))
    parts = [lead, _title(record)]
    note = _clean(record.note)
    host = record.host
    if host and (_host_title(host) or host.pages or host.volume):
        year = _year(record, host)
        pages = _pages(host.pages)
        # The 1950s volumes print the year in two digits ("IV, 52, p. 49"), which the parser may keep as the issue or
        # volume: the year written out stands in its place.
        volume, issue = (value if value != year[2:] or not re.fullmatch(r"19\d\d", year) else "" for value in (_clean(host.volume), _clean(host.issue)))
        # The same for two years: "50–51" beside "1950–1951".
        both = re.fullmatch(r"19(\d\d)([-–])19(\d\d)", year)
        if both:
            short = re.compile(rf"{both.group(1)}\s*[-–]\s*{both.group(3)}")
            volume, issue = ("" if short.fullmatch(value) else value for value in (volume, issue))
        # Two years in two digits ("VI, 53–54"), kept as the issue of an entry without a year: written out.
        if not year:
            span = _short_years(issue, record.bgb_year)
            if span:
                year, issue = span, ""
        if record.type == "article":
            parts.append(_sentence([_host_title(host), volume, issue, year, pages]))
        else:
            # The editors as printed keep their printed role ("(dir.)", "(red.)"); else those of the fields.
            editors_of_host = editors_before_host(record.printed, host.title) or _editors(host.editors)
            book = _sentence([editors_of_host, _host_title(host)])
            book = f"In: {book}" if book else ""
            parts.append(_sentence([book, volume]))
            # The manuscripts keep a chapter's imprint on the entry, the printed volumes on its book.
            parts.append(_sentence([*_publisher(host.publisher or record.publisher), year, pages]))
    else:
        imprint = _publisher(record.publisher)
        # A place printed before a two-digit year ("Mons, 51, 78 p.") that the parser kept as the note.
        if not imprint and note_is_place(record):
            imprint, note = [_clean(record.note)], ""
        parts.append(_sentence([*imprint, _year(record, None), _clean(record.extent)]))
    line = ""
    for part in (part for part in parts if part):
        line = f"{line}{'' if not line else ' ' if line.endswith(('.', '?', '!')) else '. '}{part}"
    series = record.series
    if series and _clean(series.title):
        # Without the brackets the series was printed in, which the parse may have kept.
        series_title = _clean(series.title.strip().strip("()"))
        line = f"{line} ({_sentence([series_title, _clean((series.number or '').strip('()'))])})"
    if _bracketed_note(record):
        line = f"{line} {_bracketed_note(record)}"
    if note:
        line = f"{line}{' ' if line.endswith('.') else '. '}— {note}"
    return f"{line}." if line and not line.endswith((".", "?", "!", ")")) else line


def coverage(printed: str | None, composed: str, supplied: Iterable[str] = ()) -> float:
    """How closely ``composed`` renders the printed line: the share of the printed line's words it holds, or, when
    smaller, the share of its own words that are printed, so that a word repeated or invented counts against it too.
    A year printed in two digits ("51") counts when the composed line has it in four ("1951"); the words of
    ``supplied`` (a journal named for "Ibid.", a year taken from the volume) are not counted as invented."""
    wanted = words(printed)
    if not wanted:
        return 1.0
    own = words(composed)
    held = Counter(own)
    short_years = {word[2:]: word for word in held if re.fullmatch(r"1[89]\d\d", word)}
    found = 0
    for word in wanted:
        if held[word] > 0:
            held[word] -= 1
            found += 1
        elif word in short_years and held[short_years[word]] > 0:
            held[short_years[word]] -= 1
            found += 1
    allowed = Counter(words(" ".join(supplied)))
    extra = 0
    for word, left in held.items():
        extra += max(0, left - allowed[word])
    counted = len(own) - sum(min(left, allowed[word]) for word, left in held.items())
    return min(found / len(wanted), (counted - extra) / counted if counted else 1.0)


def supplied(record: Record) -> list[str]:
    """What the composed line may add to the printed one: the journal or book of a line that names it elsewhere, and
    the year when the printed line has none or has it only in the volume."""
    out: list[str] = []
    printed = _fold(record.printed or "")
    flags = set(record.provenance.flags or [])
    host = record.host
    # The host comes from elsewhere than this line: the entry before ("Ibid."), the volume a "cf. n°" points to (its
    # id), or, in the catalogue, the journal's or book's own record, whose full title, editors and imprint the line of
    # the export leaves out.
    if host and (
        re.search(r"\b(?:ibid|ibidem|id|idem)\b", printed) or "host-from-ibid" in flags or host.id or record.source == "vsmart"
    ):
        out += [host.title or "", host.subtitle or "", host.volume or "", host.issue or ""]
        out += [_names(host.editors), " ".join(_publisher(host.publisher))]
    # The catalogue's record has the series and the translated title its line of the export leaves out.
    if record.source == "vsmart":
        out += [record.series.title or "", record.series.number or ""] if record.series else []
        out.append(record.title_translated or "")
    year = _year(record, record.host)
    if year:
        out.append(year)
    return out


def apply_display(records: list[Record]) -> dict[str, int]:
    """Give every entry its composed line and its coverage; count those shown (``SHOW_FROM``)."""
    counts: Counter[str] = Counter()
    for record in records:
        if record.role != "entry":
            record.composed, record.composed_coverage = None, None
            continue
        line = compose(record)
        record.composed = line or None
        record.composed_coverage = round(coverage(record.printed, line, supplied(record)), 3) if line and not _LEANS.match(line) else 0.0
        counts["entries"] += 1
        counts["shown" if shown(record) else "printed kept"] += 1
    return dict(counts)


def shown(record: Record) -> bool:
    """Whether the site shows the composed line (else the printed one)."""
    return bool(record.composed and record.title and (record.composed_coverage or 0) >= SHOW_FROM)


def report(records: list[Record], sample: int = 12) -> str:
    """How often the composed line would be shown, per source and type, with examples on both sides of the line."""
    table: dict[tuple[str, str], list[float]] = defaultdict(list)
    below: dict[str, list[Record]] = defaultdict(list)
    above: dict[str, list[Record]] = defaultdict(list)
    for record in records:
        if record.role != "entry" or record.is_cross_listing or record.duplicate_of or record.composed is None:
            continue
        table[(record.source, record.type)].append(record.composed_coverage or 0.0)
        # A fixed spread of examples: every so many ids, not a random draw, so a report can be compared with the next.
        bucket = below if not shown(record) else above
        if len(bucket[record.source]) < sample and hash_id(record.id) % 97 == 0:
            bucket[record.source].append(record)
    lines = [
        "# The composed citation line",
        "",
        f"Shown when it holds at least {SHOW_FROM:.0%} of the printed line's words (`bhb/display.py`).",
        "",
        "| Source | Type | Entries | Shown | Mean coverage |",
        "|---|---|---:|---:|---:|",
    ]
    totals: dict[str, list[float]] = defaultdict(list)
    for (source, kind), values in sorted(table.items(), key=lambda item: (item[0][0], -len(item[1]))):
        totals[source].extend(values)
        if len(values) < 200:
            continue
        lines.append(f"| {source} | {kind} | {len(values):,} | {_share(values):.0%} | {sum(values) / len(values):.2f} |")
    lines += ["", "| Source | Entries | Shown |", "|---|---:|---:|"]
    everything = [value for values in totals.values() for value in values]
    for source, values in sorted(totals.items()):
        lines.append(f"| {source} | {len(values):,} | {_share(values):.0%} |")
    lines.append(f"| all | {len(everything):,} | {_share(everything):.0%} |")
    for title, bucket in (("Kept as printed (below the line)", below), ("Shown composed", above)):
        lines += ["", f"## {title}", ""]
        for source, examples in sorted(bucket.items()):
            lines += [f"### {source}", ""]
            for record in examples:
                lines += [
                    f"- `{record.id}` ({record.composed_coverage:.2f})",
                    f"  - printed: {record.printed}",
                    f"  - composed: {record.composed}",
                ]
            lines.append("")
    return "\n".join(lines) + "\n"


def _share(values: list[float]) -> float:
    return sum(value >= SHOW_FROM for value in values) / len(values) if values else 0.0


def hash_id(text: str) -> int:
    """A stable number for an id (Python's ``hash`` changes between runs)."""
    value = 2166136261
    for char in text.encode():
        value = ((value ^ char) * 16777619) & 0xFFFFFFFF
    return value
