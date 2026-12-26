"""Command line for the BHB-BGB pipeline.

    bhb ingest straive
    bhb ingest pdfvol
    bhb ingest vsmart
    bhb merge
    bhb build
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from bhb.gold import format_score, load_gold, score_records, write_sample
from bhb.ingest.jats import load_jats, straive_paths
from bhb.ingest.pdf_volume import convert_pdf
from bhb.ingest.vsmart import load_vsmart
from bhb.io_utils import read_jsonl, write_jsonl
from bhb.merge import heading_warnings, merge_records, write_report, write_scheme
from bhb.mods import export_mods
from bhb.model import Record
from bhb.paths import build_dir, raw_root, repo_root
from bhb.release import release_command, write_release


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="bhb", description="Bibliography of Belgian History pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="read one source into JSON Lines")
    ingest_sub = ingest.add_subparsers(dest="source", required=True)
    straive = ingest_sub.add_parser("straive", help="STRAIVE JATS, 1952–1963 and 1966–2007")
    straive.add_argument("--out", type=Path)
    pdfvol = ingest_sub.add_parser("pdfvol", help="1964, 1965 and 2008 from PDF")
    pdfvol.add_argument("--out", type=Path)
    pdfvol.add_argument("--skip-convert", action="store_true", help="do not rebuild BGB_2008.xml")
    pdfyears = ingest_sub.add_parser("pdfyears", help="the printed yearly volumes 2009–2017 from PDF (data/raw/pdf/BGB_<year>.pdf); not merged into the build")
    pdfyears.add_argument("--out", type=Path)
    manuscript = ingest_sub.add_parser("manuscript", help="the editor's Word manuscripts (2018–2023) in <raw>/manuscripts; not merged into the build")
    manuscript.add_argument("--out", type=Path)
    manuscript.add_argument("--check", action="store_true", help="read and report only: per year the entries against the last reading; writes nothing")
    vsmart = ingest_sub.add_parser("vsmart", help="State Archives exports, 2009–2017")
    vsmart.add_argument("--out", type=Path)

    merge = sub.add_parser("merge", help="combine the three JSON Lines files")
    merge.add_argument("--with-manuscripts", action="store_true", help="also merge build/manuscript.jsonl (the editor's unpublished Word manuscripts)")
    merge.add_argument("--with-print-years", action="store_true", help="also merge build/pdfyears.jsonl (the printed volumes 2009–2017)")
    merge.add_argument("--out", type=Path)
    build_parser = sub.add_parser("build", help="ingest every source, merge, and categorise")
    build_parser.add_argument("--with-manuscripts", action="store_true", help="also ingest and merge the editor's unpublished Word manuscripts (2018–2023)")
    build_parser.add_argument("--with-print-years", action="store_true", help="also ingest and merge the printed volumes 2009–2017 (linked to the catalogue's records by bhb journals apply)")

    categorise = sub.add_parser("categorise", help="assign period and theme")
    categorise_sub = categorise.add_subparsers(dest="categorise_command", required=True)
    draft = categorise_sub.add_parser("draft", help="refresh heading proposals and categorise the built records")
    draft.add_argument("--tau-code", type=float)
    draft.add_argument("--tau-theme", type=float)
    draft.add_argument("--records", type=Path)
    propose = categorise_sub.add_parser(
        "propose", help="local models propose a code for each unreviewed printed heading of 1952–1992 (build/headings/)")
    propose.add_argument("--limit", type=int, help="only the largest N groups (a trial)")
    propose.add_argument("--local", action="store_true", help="the local model (mlx) instead of OpenRouter")
    categorise_sub.add_parser(
        "accept", help="take the proposals where the local model and the classifier agree (data/curated/heading_proposals.csv)")

    gold = sub.add_parser("gold", help="sample entries for correction, or score a corrected sheet")
    gold_sub = gold.add_subparsers(dest="gold_command", required=True)
    sample = gold_sub.add_parser("sample", help="write a stratified sample of print entries")
    sample.add_argument("--n", type=int, default=300)
    sample.add_argument("--seed", type=int, default=2026)
    sample.add_argument("--out", type=Path)
    score = gold_sub.add_parser("score", help="field accuracy against a corrected sheet")
    score.add_argument("--gold", type=Path, nargs="*", help="defaults to the intern 1992 sheets")

    export = sub.add_parser("export", help="write the semantic record out for archive and exchange")
    export_sub = export.add_subparsers(dest="export_command", required=True)
    mods = export_sub.add_parser("mods", help="MODS 3.8, one collection per BGB year")
    mods.add_argument("--out", type=Path)
    skos = export_sub.add_parser("skos", help="the BHB scheme, periods and themes as SKOS (Turtle)")
    skos.add_argument("--out", type=Path)

    similar = sub.add_parser("similar", help="embed every entry and store its nearest neighbours (needs the embed extra)")
    similar.add_argument("--model", default=None, help="sentence-transformers model name")
    similar.add_argument("--k", type=int, default=None, help="neighbours per record")
    similar.add_argument("--batch-size", type=int, default=128)
    similar.add_argument("--records", type=Path)

    facets = sub.add_parser("facets", help="facet values from neighbours in meaning (needs the embed extra)")
    facets_sub = facets.add_subparsers(dest="facets_command", required=True)
    facets_sub.add_parser("suggest", help="measure on held-out years; write build/facet_report.md and a review file")
    facets_sub.add_parser("apply", help="add suggested periods and subject areas to build/records.jsonl, marked as suggested")

    display = sub.add_parser("display", help="the citation line composed from the fields, beside the printed one")
    display_sub = display.add_subparsers(dest="display_command", required=True)
    display_sub.add_parser("apply", help="write each entry's composed line and its coverage into build/records.jsonl")
    display_sub.add_parser("report", help="how often the composed line is shown, with examples: build/display_report.md")

    places = sub.add_parser("places", help="places of the printed place indexes (1993–2007)")
    places_sub = places.add_subparsers(dest="places_command", required=True)
    places_sub.add_parser("apply", help="write the indexed places into build/records.jsonl")

    topicmap = sub.add_parser("topicmap", help="the topic map: layout, named regions, positions in the records")
    topicmap_sub = topicmap.add_subparsers(dest="topicmap_command", required=True)
    topicmap_sub.add_parser("layout", help="place every entry (UMAP) and cut the map into regions: build/topicmap/layout.npz")
    tnames = topicmap_sub.add_parser("names", help="name the regions with the local model: data/curated/topic_regions.json")
    tnames.add_argument("--remote", action="store_true", help="through OpenRouter instead (Mistral Small, cached; minutes, about $0.10)")
    tdedupe = topicmap_sub.add_parser("dedupe", help="rename the regions that share a name (data/curated/topic_regions.json)")
    tdedupe.add_argument("--remote", action="store_true", help="through OpenRouter instead of the local model")
    topicmap_sub.add_parser("apply", help="write each entry's position and region into build/records.jsonl")

    language = sub.add_parser("language", help="language of publication from the title (needs the language extra)")
    language_sub = language.add_subparsers(dest="language_command", required=True)
    language_sub.add_parser("apply", help="write suggested languages into build/records.jsonl")
    language_sub.add_parser("sample", help="write a sample per decade to label by hand: data/curated/language/sample.csv")
    language_sub.add_parser("score", help="score the suggestions in build/records.jsonl against the labelled sample")

    identifiers = sub.add_parser("identifiers", help="DOIs from Crossref (docs/IDENTIFIER_PROPOSAL.md)")
    identifiers_sub = identifiers.add_subparsers(dest="identifiers_command", required=True)
    pilot = identifiers_sub.add_parser("pilot", help="match a sample of recent articles and chapters; write build/identifiers/pilot.csv")
    pilot.add_argument("--size", type=int, default=1000)
    pilot.add_argument("--seed", type=int, default=1)
    match = identifiers_sub.add_parser("match", help="match every article and chapter of one source; write build/identifiers/<source>.csv")
    match.add_argument("--source", default="vsmart", help="vsmart, print-straive, print-pdf, manuscript or all")
    match.add_argument("--new", action="store_true", help="only the entries that are not on the site yet (build/records.deployed-*.jsonl, the newest) and have no row in the source's file; the other rows are kept")
    match.add_argument("--backlog", action="store_true", help="with --new: also the entries on the site that were never asked (8,667 on 24 Nov 2026, mostly entries the citation pass made articles or chapters)")
    match.add_argument("--patient", type=int, default=0, metavar="N", help="when Crossref throttles, wait half an hour and go on, up to N times")
    match.add_argument("--offline", action="store_true", help="use only the answers already in the cache")
    applying = identifiers_sub.add_parser("apply", help="write the accepted DOI, ISBN and ISSN matches into build/records.jsonl")
    applying.add_argument("--rescore", action="store_true", help="judge matches again for entries whose fields changed since matching (after the citation pass)")
    identifiers_sub.add_parser("ocr", help="list words and names that differ from the matched source: build/identifiers/ocr-proposals.csv")
    openlib = identifiers_sub.add_parser("openlibrary", help="ISBNs for books from 1970 on from Open Library; write build/identifiers/openlibrary.csv")
    openlib.add_argument("--limit", type=int, default=None, help="only N books, spread over the years, for a trial")
    openlib.add_argument("--hosts", action="store_true", help="the collected volumes of chapters instead: build/identifiers/openlibrary-hosts.csv")
    identifiers_sub.add_parser("kbr-harvest", help="harvest KBR's Belgian Bibliography (OAI-PMH) by date windows into build/external/kbr; resumable")
    identifiers_sub.add_parser("opac-apply", help="name the hosts missing from the V-Smart export in build/records.jsonl from build/external/opac (a merge does it too)")
    opac = identifiers_sub.add_parser("opac-hosts", help="fetch the host records missing from the V-Smart export from the State Archives' public catalogue into build/external/opac; slow, resumable")
    opac.add_argument("--interval", type=float, default=None, help="seconds between requests (default 5)")
    opac.add_argument("--limit", type=int, default=None, help="only the first N, for a trial")
    kbr = identifiers_sub.add_parser("kbr", help="match books and volumes to the KBR harvest (build/identifiers/kbr.csv), then fetch their ermes records")
    kbr.add_argument("--offline", action="store_true", help="match only; fetch no ermes records")
    vabb = identifiers_sub.add_parser("vabb", help="match entries from 1999 on to the VABB-SHW open data in build/external; write build/identifiers/vabb.csv")
    vabb.add_argument("--limit", type=int, default=None, help="only the first N entries, for a trial")
    sample = identifiers_sub.add_parser("sample", help="match a sample of printed articles and chapters across the years, as an answer key")
    sample.add_argument("--size", type=int, default=3000)
    sample.add_argument("--seed", type=int, default=2)

    cands = sub.add_parser("candidates", help="publications the bibliography may lack, from other sources")
    cands_sub = cands.add_subparsers(dest="candidates_command", required=True)
    cvabb = cands_sub.add_parser("vabb", help="VABB-SHW candidates for the years still to be collected, for review (internal): build/candidates/vabb-<year>.csv, .jsonl and .ris, and vabb-report.md")
    cvabb.add_argument("--year", type=int, action="append", help="the year, or several (default: vabb_candidates.CANDIDATE_YEARS)")
    cvabb.add_argument("--threshold", type=float, default=None, help="score from which a publication is proposed (default: vabb_candidates.THRESHOLD)")

    ccross = cands_sub.add_parser("crossref", help="candidates from Crossref for one year, by the journals of earlier volumes, for review (internal): build/candidates/crossref-<year>.csv, .jsonl and .ris, and crossref-report.md")
    ccross.add_argument("--year", type=int, default=2024)
    ccross.add_argument("--threshold", type=float, default=None, help="score from which an article is proposed (default: crossref_candidates.THRESHOLD)")

    ckbr = cands_sub.add_parser("kbr", help="candidates from KBR's Belgian Bibliography for one year, from the harvest on disk, for review (internal): build/candidates/kbr-<year>.csv, .jsonl and .ris, and kbr-report.md")
    ckbr.add_argument("--year", type=int, default=2024)
    ckbr.add_argument("--threshold", type=float, default=None, help="score from which a book is proposed (default: kbr_candidates.THRESHOLD)")
    ckbr.add_argument("--fetch", action="store_true", help="ask KBR for the year of publication of the proposals not in the cache (one a second)")

    journals = sub.add_parser("journals", help="one name per journal (docs/JOURNAL_PROPOSAL.md)")
    journals_sub = journals.add_subparsers(dest="journals_command", required=True)
    journals_sub.add_parser("apply", help="resolve Ibid., write data/curated/journals.csv and the spelling map, give articles a journal id")

    corr = sub.add_parser("corrections", help="OCR and print corrections (data/curated/corrections.csv, ocr_persee.csv)")
    corr_sub = corr.add_subparsers(dest="corrections_command", required=True)
    corr_sub.add_parser("persee", help="write data/curated/ocr_persee.csv from the STRAIVE–Persée comparison of 1960–69 (build/persee/)")
    corr_sub.add_parser("names", help="write data/curated/ocr_names.csv: names misread by OCR, from the names' spellings and KBR's authors (build/external/kbr/)")
    corr_sub.add_parser("apply", help="apply the correction files to build/records.jsonl (a build applies them too)")
    citations = sub.add_parser("citations", help="the LLM clean-up pass over printed citations (OpenRouter)")
    citations_sub = citations.add_subparsers(dest="citations_command", required=True)
    cpilot = citations_sub.add_parser("pilot", help="score models and the parser against the DOI and gold answer keys, in batches")
    cpilot.add_argument("--model", action="append", required=True, help="an OpenRouter model id with a pinned version (repeatable)")
    cpilot.add_argument("--per-decade", type=int, default=30, help="batches with a keyed entry per decade, besides the gold sheets' batches")
    cpilot.add_argument("--single", action="store_true", help="also send every keyed entry alone, to compare with batches")
    cpilot.add_argument("--provider", help="one OpenRouter provider without fallbacks (deepinfra/fp8, mistral/eu); Mistral models go to mistral/eu by default")
    cpilot.add_argument("--reasoning", help="reasoning effort to ask for (none, minimal, low, …); the model's default if omitted")
    cpilot.add_argument("--xml", action="store_true", help="send the vendor's JATS mark-up of each STRAIVE entry instead of the plain text")
    cpilot.add_argument("--workers", type=int, default=8)
    cpilot.add_argument("--seed", type=int, default=3)
    ckey = citations_sub.add_parser("key", help="score the parser and prompt variants on the hand-checked key (data/curated/citations/key.csv)")
    ckey.add_argument("--model", action="append", required=True)
    ckey.add_argument("--variant", choices=["v3", "v4", "v4-draft"], default="v4",
                      help="v3: one answer with translations; v4: parsing only; v4-draft: v4 checking the parser's draft")
    ckey.add_argument("--batch-size", type=int, default=10)
    ckey.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ckey.add_argument("--reasoning")
    ckey.add_argument("--provider")
    ckey.add_argument("--workers", type=int, default=3)
    crun = citations_sub.add_parser("run", help="the full pass: parse the printed entries (prompt v4) and translate every title, into build/citations/run/")
    crun.add_argument("--model", default="mistralai/mistral-small-2603")
    crun.add_argument("--years", type=int, nargs="*", help="only these print years (a test run)")
    crun.add_argument("--workers", type=int, default=6)
    crun.add_argument("--no-translate", action="store_true")
    crun.add_argument("--all", dest="everything", action="store_true", help="ask for every entry again, also those whose printed text is unchanged since their answer")
    crun.add_argument("--retry-unanswered", action="store_true", help="also ask again for the entries the model gave no answer for")
    crun.add_argument("--dry-run", action="store_true", help="send nothing: count what is in the cache and what would be asked (written to run-dry/)")
    capply = citations_sub.add_parser("apply", help="write the full pass's fields and title translations into build/records.jsonl (after bhb build)")
    capply.add_argument("--run", default="run", help="the run's folder under build/citations/")
    cocr = citations_sub.add_parser("ocr", help="compare STRAIVE with the Persée digitisation of 1960–69 and score the model's OCR fixes on it")
    cocr.add_argument("--model", default="mistralai/mistral-small-2603")
    cocr.add_argument("--batches", type=int, default=150)
    cocr.add_argument("--seed", type=int, default=5)
    cocr.add_argument("--workers", type=int, default=3)
    ccheck = citations_sub.add_parser("check-translations", help="judge every title translation and translate the wrong ones again, one title at a time (plan §4h)")
    ccheck.add_argument("--limit", type=int, help="only the first N titles (a trial; the file is not changed)")
    ccheck.add_argument("--ids", nargs="*", help="only these entries (a trial; the file is not changed)")
    ccheck.add_argument("--workers", type=int, default=8)
    ctrans = citations_sub.add_parser("translate", help="translate a sample of titles into nl, fr and en, title only, for a hand check and a cost")
    ctrans.add_argument("--model", action="append", required=True)
    ctrans.add_argument("--per-language", type=int, default=50)
    ctrans.add_argument("--provider", help="one OpenRouter provider without fallbacks (deepinfra/fp8, mistral/eu); Mistral models go to mistral/eu by default")
    ctrans.add_argument("--reasoning")
    ctrans.add_argument("--workers", type=int, default=8)
    ctrans.add_argument("--seed", type=int, default=4)

    chain = sub.add_parser("chain", help="the README's release chain as one command (bhb/chain.py); stops before paying for more than allowed")
    chain.add_argument("--list", action="store_true", help="print the numbered steps and stop")
    chain.add_argument("--from", dest="start", help="first step, by number or label (default: build)")
    chain.add_argument("--to", dest="stop", help="last step, by number or label (default: release)")
    chain.add_argument("--map", action="store_true", help="also make the topic map's layout and region names again (about two hours)")
    chain.add_argument("--remote-names", action="store_true", help="with --map: name the regions through OpenRouter (minutes, about $0.10)")
    chain.add_argument("--without-manuscripts", action="store_true", help="build without the editor's manuscripts (they are on the site since 24 Nov 2026)")
    chain.add_argument("--without-print-years", action="store_true", help="build without the printed volumes 2009–2017 (on the site since 24 Nov 2026)")
    chain.add_argument("--backlog", action="store_true", help="also ask Crossref for the entries on the site that were never asked (8,667 on 24 Nov 2026; hours)")
    chain.add_argument("--max-parse", type=int, default=0, help="parse requests not in the cache the paid step may send (default 0)")
    chain.add_argument("--max-translate", type=int, default=0, help="translation requests the paid step may send (default 0)")
    chain.add_argument("--print", dest="print_only", action="store_true", help="show the commands that would run, run nothing")
    comparison = sub.add_parser("compare", help="compare build/records.jsonl with the data on the site (build/records.deployed-*.jsonl, the newest); stops with 2 when something went missing")
    comparison.add_argument("--old", type=Path)
    comparison.add_argument("--new", type=Path)
    comparison.add_argument("--report", action="store_true", help="report only; never stop")
    release = sub.add_parser("release", help="pack the derived dataset for a GitHub release")
    release.add_argument("--records", type=Path)
    release.add_argument("--out", type=Path)

    args = parser.parse_args(argv)
    if args.command == "build":
        build(with_manuscripts=args.with_manuscripts, with_print_years=args.with_print_years)
        return
    if args.command == "categorise" and args.categorise_command == "draft":
        _categorise_draft(args.tau_code, args.tau_theme, args.records)
        return
    if args.command == "categorise" and args.categorise_command == "propose":
        from bhb.heading_review import propose

        propose(_load_built_records(), build_dir() / "headings", limit=args.limit, local=args.local)
        return
    if args.command == "categorise" and args.categorise_command == "accept":
        from bhb.heading_review import accept

        accept(build_dir() / "headings")
        return
    if args.command == "display":
        from bhb.display import apply_display, report

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        if args.display_command == "apply":
            counts = apply_display(records)
            write_jsonl(path, records)
            print(f"display: {counts} → {path}")
        else:
            out = build_dir() / "display_report.md"
            out.write_text(report(records), encoding="utf-8")
            print(f"display report → {out}")
        return
    if args.command == "places" and args.places_command == "apply":
        from bhb.places import apply_places

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        counts = apply_places(records, raw_root())
        write_jsonl(path, records)
        print(f"places: {counts} → {path}")
        return
    if args.command == "language":
        _language(args.language_command)
        return
    if args.command == "identifiers" and args.identifiers_command == "pilot":
        _identifiers_pilot(args.size, args.seed)
        return
    if args.command == "identifiers" and args.identifiers_command == "match":
        _identifiers_match(args.source, args.offline, args.new, args.patient, args.backlog)
        return
    if args.command == "identifiers" and args.identifiers_command == "apply":
        from bhb.identifiers import apply_identifiers

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        counts = apply_identifiers(records, build_dir() / "identifiers", build_dir() / "cache" / "crossref", rescore=args.rescore)
        from bhb.identifiers import open_access

        counts.update(open_access(records, build_dir() / "cache" / "openalex"))
        from bhb.identifiers import orcids

        counts.update(orcids(records, build_dir() / "cache" / "openalex-authors"))
        from bhb.kbr import apply_kbr

        counts.update(apply_kbr(records, build_dir() / "identifiers", build_dir() / "cache" / "kbr-ermes"))
        write_jsonl(path, records)
        print(f"identifiers: {counts} → {path}")
        return
    if args.command == "identifiers" and args.identifiers_command == "ocr":
        import csv

        from bhb.identifiers import ocr_proposals

        rows = ocr_proposals(read_jsonl(build_dir() / "records.jsonl"), build_dir() / "identifiers", build_dir() / "cache" / "crossref")
        out = build_dir() / "identifiers" / "ocr-proposals.csv"
        with out.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, ["id", "field", "ours", "theirs", "source"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} proposals ({sum(row['field'] == 'author' for row in rows)} author names) → {out}")
        return
    if args.command == "candidates" and args.candidates_command == "vabb":
        from bhb.vabb_candidates import THRESHOLD

        _candidates_vabb(THRESHOLD if args.threshold is None else args.threshold, args.year)
        return
    if args.command == "candidates" and args.candidates_command == "crossref":
        from bhb.crossref_candidates import THRESHOLD

        _candidates_crossref(args.year, THRESHOLD if args.threshold is None else args.threshold)
        return
    if args.command == "candidates" and args.candidates_command == "kbr":
        from bhb.kbr_candidates import THRESHOLD

        _candidates_kbr(args.year, THRESHOLD if args.threshold is None else args.threshold, args.fetch)
        return
    if args.command == "identifiers" and args.identifiers_command == "kbr-harvest":
        from bhb.identifiers import USER_AGENT
        from bhb.kbr_harvest import fetcher, harvest

        fetched = harvest(build_dir() / "external" / "kbr", fetcher(USER_AGENT))
        print(f"kbr: {fetched} pages fetched now → {build_dir() / 'external' / 'kbr'}")
        return
    if args.command == "identifiers" and args.identifiers_command == "opac-apply":
        from bhb.merge import apply_catalogue_hosts

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        counts = apply_catalogue_hosts(records, _catalogue_hosts())
        write_jsonl(path, records)
        print(f"opac: {counts} → {path}")
        return
    if args.command == "identifiers" and args.identifiers_command == "opac-hosts":
        from bhb.identifiers import USER_AGENT
        from bhb import opac_harvest

        numbers = opac_harvest.missing_hosts(build_dir() / "records.jsonl")[: args.limit]
        folder = build_dir() / "external" / "opac" / "records"
        print(f"opac: {len(numbers)} missing host records", flush=True)
        interval = opac_harvest.INTERVAL if args.interval is None else args.interval
        counts = opac_harvest.harvest(numbers, folder, opac_harvest.Session(USER_AGENT), interval=interval)
        hosts = [r for r in opac_harvest.parse_folder(folder) if r["number"] in set(numbers)]
        out = build_dir() / "external" / "opac" / "hosts.jsonl"
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in hosts), encoding="utf-8")
        print(f"opac: {counts} → {out} ({len(hosts)} records)")
        return
    if args.command == "identifiers" and args.identifiers_command == "kbr":
        _identifiers_kbr(args.offline)
        return
    if args.command == "identifiers" and args.identifiers_command == "openlibrary":
        _identifiers_openlibrary_hosts() if args.hosts else _identifiers_openlibrary(args.limit)
        return
    if args.command == "identifiers" and args.identifiers_command == "vabb":
        _identifiers_vabb(args.limit)
        return
    if args.command == "identifiers" and args.identifiers_command == "sample":
        _identifiers_sample(args.size, args.seed)
        return
    if args.command == "journals" and args.journals_command == "apply":
        from bhb.journals import apply_journals

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        counts = apply_journals(records, repo_root() / "data" / "curated")
        # The same publication listed in two volumes: one kept in search, the other linked to it (needs the
        # journal ids, so it runs here).
        from bhb.duplicates import link_duplicates

        counts.update(link_duplicates(records))
        write_jsonl(path, records)
        print(f"journals: {counts} → {path}")
        return
    if args.command == "corrections":
        _corrections(args.corrections_command)
        return
    if args.command == "citations" and args.citations_command == "pilot":
        _citations_pilot(args.model, args.per_decade, args.seed, args.single, args.reasoning, args.workers, args.provider, args.xml)
        return
    if args.command == "citations" and args.citations_command == "key":
        _citations_key(args.model, args.variant, args.batch_size, args.split, args.reasoning, args.workers, args.provider)
        return
    if args.command == "citations" and args.citations_command == "run":
        _citations_run(args.model, args.years, args.workers, not args.no_translate, args.dry_run, args.everything, args.retry_unanswered)
        return
    if args.command == "citations" and args.citations_command == "apply":
        from bhb.citations import apply_citations, load_answers, load_translations

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        run = build_dir() / "citations" / args.run
        translations = load_translations(run / "translations.jsonl") if (run / "translations.jsonl").exists() else {}
        counts = apply_citations(records, load_answers(run / "answers.jsonl"), translations)
        # The model read the text before the corrections of the build: its fields get them again.
        from bhb.corrections import apply_corrections

        counts["corrections applied again"] = apply_corrections(records, again=True)
        # Split ligatures and lost line-break hyphens the model copied into the fields (bhb/repair.py).
        from bhb.repair import repair_records

        counts.update(repair_records(records))
        write_jsonl(path, records)
        print(f"citations: {counts} → {path}")
        return
    if args.command == "citations" and args.citations_command == "ocr":
        _citations_ocr(args.model, args.batches, args.seed, args.workers)
        return
    if args.command == "citations" and args.citations_command == "check-translations":
        from bhb.translation_check import run as check_translations

        check_translations(build_dir() / "citations" / "run", build_dir() / "records.jsonl", build_dir() / "cache" / "translation-check",
                           workers=args.workers, limit=args.limit, only=set(args.ids) if args.ids else None)
        return
    if args.command == "citations" and args.citations_command == "translate":
        _citations_translate(args.model, args.per_language, args.seed, args.reasoning, args.workers, args.provider)
        return
    if args.command == "topicmap":
        _topicmap(args.topicmap_command, getattr(args, "remote", False))
        return
    if args.command == "facets" and args.facets_command == "apply":
        from bhb.facet_suggest import apply_suggestions

        path = build_dir() / "records.jsonl"
        records = read_jsonl(path)
        counts = apply_suggestions(records, build_dir())
        write_jsonl(path, records)
        print(f"facets: {counts} → {path}")
        return
    if args.command == "facets" and args.facets_command == "suggest":
        from bhb.facet_suggest import suggest_command

        for written in suggest_command(build_dir() / "records.jsonl", build_dir()):
            print(f"facets: {written}")
        return
    if args.command == "export" and args.export_command == "skos":
        from bhb.skos import write_skos

        destination = args.out or build_dir() / "skos" / "bhb.ttl"
        counts = write_skos(destination)
        print(f"skos: {counts['codes']} codes, {counts['periods']} periods, {counts['themes']} themes, {counts['facet_links']} facet links → {destination}")
        return
    if args.command == "export" and args.export_command == "mods":
        source = build_dir() / "records.jsonl"
        if not source.is_file():
            raise SystemExit("build/records.jsonl is missing; run bhb build first")
        destination = args.out or build_dir() / "mods"
        counts = export_mods(source, destination)
        total = sum(counts.values())
        print(f"mods: {total} records in {len(counts)} files → {destination}")
        return
    if args.command == "similar":
        _similar(args.model, args.k, args.batch_size, args.records)
        return
    if args.command == "chain":
        from bhb import chain as release_chain
        if args.list:
            print(release_chain.list_steps())
            return
        flags = [flag for flag, off in (("--with-manuscripts", args.without_manuscripts), ("--with-print-years", args.without_print_years)) if not off]
        steps = release_chain.plan(args.start, args.stop, args.map, flags, args.remote_names, args.backlog)
        if args.print_only:
            for number, step, step_args in steps:
                print(f"{number:>2}. bhb {' '.join(step_args)}" + ("   (after a dry run as guard)" if step.label == "citations-run" else ""))
            return
        code = release_chain.run_chain(steps, build_dir() / "chain.log", args.max_parse, args.max_translate)
        if code:
            raise SystemExit(code)
        return
    if args.command == "compare":
        from bhb.compare import run as compare_run

        code = compare_run(args.old, args.new, build_dir())
        if code and not args.report:
            raise SystemExit(code)
        return
    if args.command == "release":
        records = args.records or build_dir() / "records.jsonl"
        destination = args.out or build_dir() / "release"
        try:
            notes = write_release(records, destination)
        except FileNotFoundError as error:
            raise SystemExit(str(error)) from error
        print(f"release: {notes.parent / 'records.jsonl.gz'}")
        print(release_command(date.today().isoformat()))
        return
    if args.command == "ingest" and args.source == "straive":
        records = ingest_straive()
        count = write_jsonl(args.out or build_dir() / "straive.jsonl", records)
        print(f"straive: {count} records")
        return
    if args.command == "ingest" and args.source == "pdfvol":
        records = ingest_pdf(convert=not args.skip_convert)
        count = write_jsonl(args.out or build_dir() / "pdfvol.jsonl", records)
        print(f"pdfvol: {count} records")
        return
    if args.command == "ingest" and args.source == "pdfyears":
        records = ingest_pdf_years()
        count = write_jsonl(args.out or build_dir() / "pdfyears.jsonl", records)
        print(f"pdfyears: {count} records")
        return
    if args.command == "ingest" and args.source == "manuscript":
        records = ingest_manuscripts()
        path = build_dir() / "manuscript.jsonl"
        for line in intake_report(read_jsonl(path) if path.exists() else [], records):
            print(line)
        if args.check:
            print("check only: nothing written")
            return
        count = write_jsonl(args.out or path, records)
        print(f"manuscript: {count} records")
        return
    if args.command == "ingest" and args.source == "vsmart":
        records, labels = ingest_vsmart_records()
        count = write_jsonl(args.out or build_dir() / "vsmart.jsonl", records)
        _write_labels(labels)
        print(f"vsmart: {count} records, {len(labels)} classification codes")
        return
    if args.command == "merge":
        merged, labels = _merge_from_disk(with_manuscripts=args.with_manuscripts, with_print_years=args.with_print_years)
        _emit(merged, labels, args.out)
        return
    if args.command == "gold" and args.gold_command == "sample":
        _gold_sample(args.n, args.seed, args.out)
        return
    if args.command == "gold" and args.gold_command == "score":
        _gold_score(args.gold)
        return
    parser.error(f"unknown command {args.command}")


def build(with_manuscripts: bool = False, with_print_years: bool = False) -> list[Record]:
    straive = ingest_straive()
    write_jsonl(build_dir() / "straive.jsonl", straive)
    pdf = ingest_pdf(convert=True)
    write_jsonl(build_dir() / "pdfvol.jsonl", pdf)
    vsmart, labels = ingest_vsmart_records()
    write_jsonl(build_dir() / "vsmart.jsonl", vsmart)
    _write_labels(labels)
    manuscript = ingest_manuscripts() if with_manuscripts else None
    if manuscript is not None:
        write_jsonl(build_dir() / "manuscript.jsonl", manuscript)
    print_years = ingest_pdf_years() if with_print_years else None
    if print_years is not None:
        write_jsonl(build_dir() / "pdfyears.jsonl", print_years)
    merged, labels = merge_records(straive, pdf, vsmart, labels, manuscript=manuscript,
                                   catalogue_hosts=_catalogue_hosts(), print_years=print_years)
    from bhb.ids import carry_former_ids, migrate_ids, previous_ids

    renumbered = carry_former_ids(merged, previous_ids(build_dir() / "records.jsonl"))
    print(f"ids: {len(renumbered)} entries changed id since the previous build; their former ids are kept")
    for name, count in migrate_ids(repo_root(), renumbered).items():
        print(f"ids: {count} ids moved to their new form in {name}")
    from bhb.categorise import categorise

    print("categorise…")
    categorise(merged)
    from bhb.facet_suggest import mark_origin
    from bhb.scheme import load_theme_map

    theme_map = load_theme_map()
    for record in merged:
        mark_origin(record, theme_map)
    _emit(merged, labels, None)
    return merged


def ingest_straive() -> list[Record]:
    records: list[Record] = []
    for path in straive_paths(raw_root()):
        year_records = load_jats(path, "print-straive")
        print(f"  {path.name}: {len(year_records)}")
        records.extend(year_records)
    return records


def ingest_pdf(convert: bool = True) -> list[Record]:
    interim = raw_root() / "data" / "interim" / "print-pdf"
    pdf = raw_root() / "data" / "raw" / "pdf" / "BGB_2008.pdf"
    # A regenerated 2008 file is derived, so it is written under build/ and the raw copy stays untouched.
    generated = build_dir() / "print-pdf" / "BGB_2008.xml"
    if convert and pdf.is_file():
        generated.parent.mkdir(parents=True, exist_ok=True)
        report = convert_pdf(pdf, generated, "2008")
        print(f"  2008 PDF: {report['entries']} entries ({report['first']}–{report['last']})")
    elif not (interim / "BGB_2008.xml").is_file() and not generated.is_file():
        print("  2008 PDF not found and no BGB_2008.xml yet; that year is skipped")
    records: list[Record] = []
    for name in ("BGB_1964.xml", "BGB_1965.xml", "BGB_2008.xml"):
        path = generated if name == "BGB_2008.xml" and generated.is_file() else interim / name
        if not path.is_file():
            print(f"  missing {path.name}")
            continue
        year_records = load_jats(path, "print-pdf")
        print(f"  {path.name}: {len(year_records)}")
        records.extend(year_records)
    return records


def ingest_pdf_years(years: range = range(2009, 2018)) -> list[Record]:
    """The printed yearly volumes 2009–2017, for the entries the V-Smart exports lack; converted under build/."""
    records: list[Record] = []
    for year in years:
        pdf = raw_root() / "data" / "raw" / "pdf" / f"BGB_{year}.pdf"
        if not pdf.is_file():
            print(f"  missing {pdf.name}")
            continue
        generated = build_dir() / "print-pdf" / f"BGB_{year}.xml"
        report = convert_pdf(pdf, generated, str(year))
        year_records, front = without_front_matter(load_jats(generated, "print-pdf"))
        from bhb.ingest.manuscript import code_sections

        coded = code_sections(year_records)
        print(f"  {pdf.name}: {report['entries']} entries, {report['headings']} headings → {len(year_records)} records, "
              f"{coded} with the code of their heading, {front} paragraphs of front matter left out")
        records.extend(year_records)
    return records


def ingest_vsmart_records() -> tuple[list[Record], dict]:
    directory = raw_root() / "exports Rijksarchief"
    return load_vsmart(directory)


def ingest_manuscripts() -> list[Record]:
    """The editor's unpublished volumes: the Word manuscripts, and a volume received as the typeset PDF (the 2018 proof),
    read like the printed yearly volumes but kept as a manuscript (``typeset-proof``; the citation pass parses it)."""
    from bhb.ingest.manuscript import code_sections, load_manuscript, manuscript_paths, year_of

    folder = raw_root() / "manuscripts"
    records: list[Record] = []
    for path in manuscript_paths(folder):
        year_records, report = load_manuscript(path)
        print(f"  {path.name}: {json.dumps(report, ensure_ascii=False)}")
        records.extend(year_records)
    for pdf in sorted(folder.glob("*.pdf")):
        year = year_of(pdf)
        if year is None:
            print(f"  {pdf.name}: no BGB year in the name, left out")
            continue
        generated = build_dir() / "manuscript-pdf" / f"BGB_{year}.xml"
        report = convert_pdf(pdf, generated, str(year))
        year_records, front = without_front_matter(load_jats(generated, "manuscript"))
        for record in year_records:
            record.provenance.flags.extend(flag for flag in ("unpublished-manuscript", "typeset-proof") if flag not in record.provenance.flags)
        coded = code_sections(year_records)
        print(f"  {pdf.name}: {report['entries']} entries, {report['headings']} headings → {len(year_records)} records, "
              f"{coded} with the code of their heading, {front} paragraphs of front matter left out")
        records.extend(year_records)
    return records


def intake_report(before: list[Record], after: list[Record]) -> list[str]:
    """What a delivery changes, per year: entries before and now, how many keep their id (an entry whose text the
    editor corrected has a new one), the headings without a code, and the entries the parser is least sure of."""
    from collections import Counter

    old, new = {record.id: record for record in before}, {record.id: record for record in after}
    lines = ["", "Per year, against the last reading (build/manuscript.jsonl):"]
    for year in sorted({record.bgb_year for record in (*before, *after)}):
        ids_old = {rid for rid, record in old.items() if record.bgb_year == year}
        ids_new = {rid for rid, record in new.items() if record.bgb_year == year}
        uncoded = Counter(record.section_path[-1] for record in after if record.bgb_year == year and not record.bhb_codes and record.section_path)
        unsure = sorted((record for record in after if record.bgb_year == year), key=lambda record: record.provenance.confidence)[:3]
        lines.append(f"  {year}: {len(ids_old):,} → {len(ids_new):,} entries; {len(ids_old & ids_new):,} the same, {len(ids_new - ids_old):,} new, "
                     f"{len(ids_old - ids_new):,} gone; {sum(uncoded.values()):,} without a code")
        if ids_old and len(ids_old - ids_new) > 0.02 * len(ids_old):
            lines.append("     many ids gone: a corrected text gives an entry a new id, and its hand corrections and links go with the old one")
        lines.extend(f"     heading without a code: {heading} ({n})" for heading, n in uncoded.most_common(8))
        lines.extend(f"     least sure ({record.provenance.confidence:.2f}): {(record.printed or '')[:110]}" for record in unsure
                     if record.provenance.confidence < 0.6 and record.id not in old)
    return lines


def without_front_matter(records: list[Record]) -> tuple[list[Record], int]:
    """The entries of a volume read from its PDF, without the paragraphs before its first section heading: the
    volumes of 2016 and 2017 and the 2018 proof open with the Commission's officers, its reading committee and a
    user's guide, which the reader took for entries (40 paragraphs; spot check of 24 Nov 2026)."""
    kept = [record for record in records if record.section_path]
    return kept, len(records) - len(kept)


def _catalogue_hosts() -> dict[int, dict]:
    """The host records fetched from the public catalogue (``bhb identifiers opac-hosts``), by record number."""
    path = build_dir() / "external" / "opac" / "hosts.jsonl"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as lines:
        return {row["number"]: row for row in map(json.loads, lines) if row.get("number")}


def _merge_from_disk(with_manuscripts: bool = False, with_print_years: bool = False) -> tuple[list[Record], dict]:
    folder = build_dir()
    labels: dict = {}
    label_path = folder / "bhb_codes.json"
    if label_path.is_file():
        labels = json.loads(label_path.read_text(encoding="utf-8"))
    return merge_records(
        read_jsonl(folder / "straive.jsonl"),
        read_jsonl(folder / "pdfvol.jsonl"),
        read_jsonl(folder / "vsmart.jsonl"),
        labels,
        manuscript=read_jsonl(folder / "manuscript.jsonl") if with_manuscripts else None,
        print_years=read_jsonl(folder / "pdfyears.jsonl") if with_print_years else None,
        catalogue_hosts=_catalogue_hosts(),
    )


def _language(command: str) -> None:
    import csv

    from bhb import language

    path = build_dir() / "records.jsonl"
    if not path.is_file():
        raise SystemExit("build/records.jsonl is missing; run bhb build first")
    records = read_jsonl(path)
    sheet = repo_root() / "data" / "curated" / "language" / "sample.csv"
    if command == "apply":
        counts = language.suggest(records)
        write_jsonl(path, records)
        print(f"language: {dict(sorted(counts.items(), key=lambda item: -item[1]))} → {path}")
    elif command == "sample":
        if sheet.exists():
            raise SystemExit(f"{sheet} exists and holds checked labels; move it away first")
        sheet.parent.mkdir(parents=True, exist_ok=True)
        rows = language.sample_rows(records)
        with sheet.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, language.SAMPLE_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"language: {len(rows)} entries to check → {sheet}")
    elif command == "score":
        with sheet.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        for period, scores in language.score_rows(records, rows).items():
            print(f"{period:>6}  checked {scores['checked']:>3}  coverage {scores['coverage']:.1%}  "
                  f"precision {scores['precision']:.1%}  first language right {scores['first language right']:.1%}")


def _categorise_draft(tau_code: float | None, tau_theme: float | None, records_path: Path | None) -> None:
    from bhb.categorise import categorise

    path = records_path or build_dir() / "records.jsonl"
    if not path.is_file():
        raise SystemExit("build/records.jsonl is missing; run bhb build first")
    records = read_jsonl(path)
    categorise(records, tau_code=tau_code, tau_theme=tau_theme)
    count = write_jsonl(path, records)
    print(f"categorise: {count} records → {path}")


def _gold_sample(n: int, seed: int, out: Path | None) -> None:
    records = _load_built_records()
    destination = out or repo_root() / "data" / "curated" / "gold" / "sample.xlsx"
    count = write_sample(records, destination, n=n, seed=seed)
    print(f"sample: {count} print entries → {destination}")


def _gold_score(paths: list[Path] | None) -> None:
    gold = load_gold(paths or None)
    records = _load_built_records()
    text = format_score(score_records(records, gold))
    print(text)
    report = build_dir() / "gold_score.md"
    report.write_text("# Gold-standard score\n\n" + text, encoding="utf-8")
    print(f"wrote {report}")


def _load_built_records() -> list[Record]:
    path = build_dir() / "records.jsonl"
    if not path.is_file():
        raise SystemExit("build/records.jsonl is missing; run bhb build first")
    return read_jsonl(path)


def _topicmap(command: str, remote: bool = False) -> None:
    import json

    import numpy as np

    from bhb import topicmap

    folder = build_dir() / "topicmap"
    folder.mkdir(parents=True, exist_ok=True)
    layout_path, regions_path = folder / "layout.npz", folder / "regions.json"
    curated = repo_root() / "data" / "curated" / "topic_regions.json"
    path = build_dir() / "records.jsonl"
    if command == "layout":
        records = read_jsonl(path)
        ids, xy = topicmap.layout(records, build_dir() / "vectors" / "BAAI__bge-m3.npz")
        member, regions = topicmap.regions(xy)
        np.savez(layout_path, ids=np.array(ids), xy=xy, member=member)
        regions_path.write_text(json.dumps([region.__dict__ for region in regions]), encoding="utf-8")
        print(f"topicmap: {len(ids)} entries placed, {len(regions)} regions → {layout_path}")
        return
    saved = np.load(layout_path, allow_pickle=False)
    ids, xy, member = [str(i) for i in saved["ids"]], saved["xy"], saved["member"]
    regions = [topicmap.Region(**row) for row in json.loads(regions_path.read_text(encoding="utf-8"))]
    if command == "names":
        records = read_jsonl(path)
        texts = {record.id: text for record in records if (text := topicmap.layout_text(record))}
        namer = _namer(remote, folder)
        names = topicmap.name_regions(ids, xy, member, regions, texts, namer)
        topicmap.dedupe_names(ids, xy, member, regions, texts, names, namer)
        # Hand corrections last, so they also reach the names the dedupe step made.
        fixed = topicmap.fix_names(names, curated.parent / "topic_name_fixes.csv")
        document = topicmap.regions_document(regions, names, topicmap.named_by(namer))
        curated.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"topicmap: {len(names)} of {len(regions)} regions named, {fixed} names corrected by hand → {curated}"
              + (f"; {namer.sent} requests sent, ${namer.cost:.2f}" if remote else ""))
        return
    if command == "dedupe":
        # The current names, with the regions that share a name renamed (also part of "names").
        records = read_jsonl(path)
        texts = {record.id: text for record in records if (text := topicmap.layout_text(record))}
        document = json.loads(curated.read_text(encoding="utf-8"))
        names = {row["id"]: row["name"] for row in document["regions"] if row.get("name")}
        namer = _namer(remote, folder)
        renamed = topicmap.dedupe_names(ids, xy, member, regions, texts, names, namer)
        topicmap.fix_names(names, curated.parent / "topic_name_fixes.csv")
        # The model that named the regions stays named; one that renamed some of them is added.
        by = document.get("named_by") or f"{topicmap.MODEL}@{topicmap.REVISION}"
        if renamed and topicmap.named_by(namer) != by:
            by = f"{by}; shared names renamed by {topicmap.named_by(namer)}"
        curated.write_text(json.dumps(topicmap.regions_document(regions, names, by), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"topicmap: names → {curated}")
        return
    if command == "apply":
        records = read_jsonl(path)
        count = topicmap.apply(records, ids, xy, member, max(region.level for region in regions))
        write_jsonl(path, records)
        print(f"topicmap: {count} entries placed → {path}")


def _namer(remote: bool, folder: Path):
    """The local model, or with ``--remote`` the same questions through OpenRouter (cached in build/topicmap/openrouter)."""
    from bhb import topicmap

    return topicmap.RemoteNamer(folder / "openrouter") if remote else topicmap.Namer(folder / "names-cache.jsonl")


def _similar(model_name: str | None, k: int | None, batch_size: int, records_path: Path | None) -> None:
    from bhb.similar import DEFAULT_K, DEFAULT_MODEL, apply, encode, neighbours, write_report

    path = records_path or build_dir() / "records.jsonl"
    if not path.is_file():
        raise SystemExit(f"{path} is missing; run bhb build first")
    model_name = model_name or DEFAULT_MODEL
    records = read_jsonl(path)
    cache = build_dir() / "vectors" / f"{model_name.replace('/', '__')}.npz"
    vectors = encode(records, model_name, cache, batch_size)
    found = neighbours(vectors, k or DEFAULT_K)
    count = apply(records, found)
    write_jsonl(path, records)
    report = build_dir() / f"similar_report.{model_name.replace('/', '__')}.md"
    write_report(report, records, vectors, found, model_name)
    print(f"similar: {count} entries with neighbours → {path}")
    print(f"report: {report}")


def _write_labels(labels: dict) -> None:
    path = build_dir() / "bhb_codes.json"
    path.write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")


def _emit(records: list[Record], labels: dict, out: Path | None) -> None:
    destination = out or build_dir() / "records.jsonl"
    count = write_jsonl(destination, records)
    write_report(build_dir() / "ingest_report.md", records)
    write_scheme(build_dir() / "scheme.json", records, labels)
    hits = sum(1 for record in records if record.role == "entry" and not record.is_cross_listing)
    print(f"merged: {count} records, {hits} search hits → {destination}")
    print(f"report: {build_dir() / 'ingest_report.md'}")
    for warning in heading_warnings(records):
        print(f"warning: {warning}")


def _identifiers_pilot(size: int, seed: int) -> None:
    from bhb.identifiers import pilot_sample

    records = read_jsonl(build_dir() / "records.jsonl")
    _identifiers_write(pilot_sample(records, size, seed), build_dir() / "identifiers" / "pilot.csv")


def _identifiers_match(source: str, offline: bool = False, new: bool = False, patient: int = 0, backlog: bool = False) -> None:
    """Match one source's articles and chapters, or all of them. A printed entry of 2009–2017 behind the catalogue's
    record is left out (the catalogue's record is asked). ``new`` asks only for the entries without a row yet that are
    not on the site (``backlog``: also those that are): a delivery's own, not what was left unasked before it."""
    import csv
    import time

    from bhb.citations import behind_catalogue
    from bhb.compare import newest_deployed
    from bhb.identifiers import Throttled

    on_site: set[str] = set()
    if new and not backlog and (deployed := newest_deployed(build_dir())):
        with deployed.open(encoding="utf-8") as lines:
            on_site = {json.loads(line)["id"] for line in lines}
    records = read_jsonl(build_dir() / "records.jsonl")
    for name in ("vsmart", "print-straive", "print-pdf", "manuscript") if source == "all" else (source,):
        out = build_dir() / "identifiers" / f"{name}.csv"
        present = {record.id for record in records}
        rows = list(csv.DictReader(out.open(encoding="utf-8"))) if new and out.exists() else []
        rows = [row for row in rows if row["id"] in present]
        known = {row["id"] for row in rows} | on_site
        chosen = [record for record in records if record.source == name and record.role == "entry" and record.type in ("article", "chapter")
                  and record.title and not behind_catalogue(record) and record.id not in known]
        print(f"{len(chosen)} articles and chapters from {name}" + (f" new ({len(rows)} rows kept)" if new else ""), flush=True)
        if not chosen:
            continue
        for pause in range(patient + 1):
            try:
                _identifiers_write(chosen, out, offline, rows)
                break
            except Throttled as error:
                if pause == patient:
                    raise SystemExit(f"crossref: {error}; nothing written, the cache keeps every answer: run the same command again later")
                print(f"crossref: {error}; waiting half an hour (pause {pause + 1} of {patient})", flush=True)
                time.sleep(1800)


def _identifiers_vabb(limit: int | None) -> None:
    import csv
    from collections import Counter

    from bhb.vabb import Index, load, match

    index = Index(load(build_dir() / "external"))
    records = [record for record in read_jsonl(build_dir() / "records.jsonl")
               if record.role == "entry" and record.title and record.year and record.year >= 1999]
    records = records[:limit] if limit else records
    out = build_dir() / "identifiers" / "vabb.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter[tuple[str, str, bool]] = Counter()
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "source", "type", "year", "host", "accepted", "vabb_id", "doi", "isbn", "issn", "title", "author",
                         "year_ok", "container", "page", "ours", "theirs", "their_container"])
        for number, record in enumerate(records, 1):
            found, pub = match(record, index)
            part = "catalogue" if record.source == "vsmart" else "print"
            counts[(part, record.type, found.accepted)] += 1
            writer.writerow([record.id, record.source, record.type, record.year, record.host.title if record.host else "", int(found.accepted),
                             pub.id if pub else "", (pub.doi or "") if pub else "", ";".join(pub.isbn) if pub else "", ";".join(pub.issn) if pub else "",
                             *(found.score.get(key, "") for key in ("title", "author", "year", "container", "page")),
                             found.our_title, found.their_title, found.their_container])
            if number % 10000 == 0:
                print(f"  {number}", flush=True)
    for (part, kind, accepted), n in sorted(counts.items()):
        print(f"{part:10} {kind:14} {'match' if accepted else 'none':5} {n}")
    print(f"vabb → {out}")


def _write_candidates(out: Path, name: str, rows: list[dict]) -> None:
    """One list of candidates as JSON Lines, as CSV for a spreadsheet and as RIS for Zotero's import."""
    import csv
    import json

    from bhb.vabb_candidates import ris

    (out / f"{name}.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    (out / f"{name}.ris").write_text("".join(ris(row) for row in rows), encoding="utf-8")
    with (out / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["group", "score", "type", "authors", "editors", "title", "container", "series", "volume", "issue", "pages", "publisher", "place", "year", "deposited", "language",
                         "language_suggested", "doi", "isbn", "issn", "reasons", "url"])
        for row in rows:
            writer.writerow([row["group"], row["score"], row["type"], *("; ".join(row.get(key, [])) for key in ("authors", "editors")),
                             *(row.get(key, "") for key in ("title", "container", "series", "volume", "issue", "pages", "publisher", "place", "year", "deposited", "language",
                                                            "language_suggested", "doi")),
                             *("; ".join(row.get(key, [])) for key in ("isbn", "issn", "reasons")), row["url"]])


def _language_table(counts: dict[int, dict[str, int]]) -> list[str]:
    return ["| Year | A | B | Together | Dutch | English | French | German | Other |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            *[f"| {year} | {n['A']} | {n['B']} | {n['A'] + n['B']} | {n['Dutch']} | {n['English']} | {n['French']} | {n['German']} | {n['other']} |"
              for year, n in counts.items()]]


def _measure_table(rows) -> list[str]:
    return ["| Score from | Proposed a year | In the volume | Precision | Recall |", "|---|---:|---:|---:|---:|",
            *[f"| {t:.2f} | {n:.0f} | {hits:.0f} | {p:.2f} | {r:.2f} |" for t, p, r, n, hits in rows]]


def _candidates_crossref(year: int, threshold: float) -> None:
    import csv

    from bhb.crossref_candidates import GROUP_A, LARGEST, TEST_YEARS, TRAIN_YEARS, SOURCE, ask_crossref, distinct, eligible, harvest, is_front, is_review, journals, listed, publication, sizes, tokens
    from bhb.language import Identifier
    from bhb.vabb_candidates import by_language, candidate_row, candidates, known_from, measure, train

    with (repo_root() / "data" / "curated" / "journals.csv").open(encoding="utf-8") as handle:
        issns = {row["id"]: row["issn"].split("|") for row in csv.DictReader(handle) if row["issn"]}
    by_issn = {issn: journal for journal, numbers in issns.items() for issn in numbers}
    seen = journals(read_jsonl(build_dir() / "records.jsonl"), issns)
    ask = ask_crossref(build_dir() / "cache" / "crossref-journals")
    size = sizes(year, {journal: issns[journal] for journal in sorted(seen)}, ask)
    kept = [journal for journal in sorted(seen) if size[journal] <= LARGEST]
    covered = [*TRAIN_YEARS, *TEST_YEARS]
    pubs, reviews = {}, {}
    for each in [*covered, year]:
        found = [publication(item) for item in harvest(each, [issns[journal] for journal in kept], ask)]
        for pub in found:
            if eligible(pub, by_issn, seen) and not is_front(pub):
                (reviews if is_review(pub) else pubs)[pub.id] = pub
        print(f"{each}: {len(found)} articles", flush=True)
    volumes = range(min(covered), max(covered) + 1)
    taken = listed(read_jsonl(build_dir() / "records.jsonl"), pubs, volumes)
    known = known_from(read_jsonl(build_dir() / "records.jsonl"), repo_root() / "data" / "curated" / "journals.csv")
    evaluation, scored = measure(pubs, set(taken), known, TRAIN_YEARS, TEST_YEARS, tokens, (0.1, 0.3, 0.5, 0.7, 0.8, 0.9, 0.95))
    model = train(pubs, set(taken), known, frozenset(covered), tokens)
    found = distinct(candidates(pubs, model, threshold, known, frozenset(taken), {year}, tokens))
    found_reviews = distinct(candidates(reviews, model, threshold, known, frozenset(taken), {year}, tokens))
    both = found + found_reviews
    all_rows = [candidate_row(pub, score, known, GROUP_A, SOURCE) for pub, score in both]
    # Crossref gives no language: Lingua's reading of the title is a suggestion, for the counts only.
    for row, reading in zip(all_rows, Identifier().read([pub.title for pub, _ in both])):
        row["language_suggested"] = reading.language or ""
    rows = all_rows[:len(found)]
    review_rows = [{**row, "kind": "review"} for row in all_rows[len(found):]]
    out = build_dir() / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    # Internal, for review in the same inbox as VABB's: not on the site, not in a release.
    _write_candidates(out, f"crossref-{year}", rows)
    _write_candidates(out, f"crossref-{year}-reviews", review_rows)
    in_volume = [answer for _, _, answer in sorted(scored, key=lambda each: -each[1])]
    counts = {year: {"A": sum(row["group"] == "A" for row in rows), "B": sum(row["group"] == "B" for row in rows), **by_language(rows)}}
    lines = [
        "# Crossref candidates", "",
        f"{len(kept)} journals of the volumes since 2015 with an ISSN and at most {LARGEST} articles a year. Measured on "
        f"{', '.join(map(str, TEST_YEARS))} ({evaluation.test} articles, {evaluation.test_positive} in the bibliography), trained on "
        f"{TRAIN_YEARS.start}–{TRAIN_YEARS.stop - 1} ({evaluation.train}, {evaluation.train_positive}); a journal counts from the volume after its first article.",
        f"Average precision {evaluation.average_precision:.2f}. Precision is a lower bound, as for VABB.", "",
        *_measure_table(evaluation.rows), "",
        *_language_table(counts), "",
        # The list's model has seen a year more and scores otherwise, so the two years are compared by rank.
        f"Of {TEST_YEARS.start}, the best {counts[year]['A']} held {in_volume[:counts[year]['A']].count(1)} of the volume, the next {counts[year]['B']} "
        f"{in_volume[counts[year]['A']:len(rows)].count(1)}.", "",
        f"Candidates from a score of {threshold:.2f}, in `crossref-{year}.csv`, `.jsonl` and `.ris` (for review, internal). Book reviews, which the "
        f"volumes do not list, are apart in `crossref-{year}-reviews.*`: {len(review_rows)}, by the same score.",
    ]
    (out / "crossref-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def _candidates_kbr(year: int, threshold: float, fetch: bool) -> None:
    from bhb.kbr import books, ermes, parse_ermes
    from bhb.kbr_candidates import DEPOSITED_WITHIN, GROUP_A, SOURCE, TEST_YEARS, TRAIN_YEARS, Earlier, distinct, listed, publication, tokens
    from bhb.vabb_candidates import by_language, candidate_row, candidates, known_from, measure, train

    deposits = range(year, year + DEPOSITED_WITHIN + 1)
    wanted = {*TRAIN_YEARS, *TEST_YEARS, *deposits}
    pubs = {book.number: publication(book) for book in books(build_dir() / "external" / "kbr") if book.shelf_year in wanted}
    taken = listed(read_jsonl(build_dir() / "records.jsonl"), pubs, build_dir() / "identifiers" / "kbr.csv")
    known = Earlier(known_from(read_jsonl(build_dir() / "records.jsonl"), repo_root() / "data" / "curated" / "journals.csv"))
    covered = frozenset([*TRAIN_YEARS, *TEST_YEARS])
    evaluation, _ = measure(pubs, taken, known, TRAIN_YEARS, TEST_YEARS, tokens)
    model = train(pubs, taken, known, covered, tokens)
    found = distinct(candidates(pubs, model, threshold, known, frozenset(taken), set(deposits), tokens))
    cache = build_dir() / "cache" / "kbr-ermes"
    missing = [pub.id for pub, _ in found if not (cache / f"{pub.id}.xml.gz").exists()]
    if fetch:
        print(f"kbr: asking for {len(missing)} fuller records (one a second)", flush=True)
        for number, key in enumerate(missing, 1):
            ermes(key, cache)
            if number % 250 == 0:
                print(f"  {number}", flush=True)
    rows, other = [], 0
    for pub, value in found:
        published = parse_ermes(ermes(pub.id, cache, offline=True) or "").year
        if published not in (None, year):
            other += 1
            continue
        row = {**candidate_row(pub, value, known, GROUP_A, SOURCE), "deposited": pub.year}
        row.pop("year")
        rows.append({**row, **({"year": published} if published else {})})
    out = build_dir() / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    # Internal, for review in the same inbox as VABB's: not on the site, not in a release.
    _write_candidates(out, f"kbr-{year}", rows)
    unknown = sum("year" not in row for row in rows)
    counts = {year: {"A": sum(row["group"] == "A" for row in rows), "B": sum(row["group"] == "B" for row in rows), **by_language(rows)}}
    lines = [
        "# KBR candidates", "",
        f"Books of the legal deposit. Measured on the deposits of {TEST_YEARS.start} ({evaluation.test} books, {evaluation.test_positive} listed), trained on those of "
        f"{TRAIN_YEARS.start}–{TRAIN_YEARS.stop - 1} ({evaluation.train}, {evaluation.train_positive}). Average precision {evaluation.average_precision:.2f}.", "",
        *_measure_table(evaluation.rows), "",
        *_language_table(counts), "",
        f"Deposited {deposits.start}–{deposits.stop - 1}, from a score of {threshold:.2f}: {len(found)}; {other} published in another year (left out), "
        f"{len(rows) - unknown} in {year}, {unknown} of a year not known yet (`--fetch`). In `kbr-{year}.csv`, `.jsonl` and `.ris` (for review, internal).",
    ]
    (out / "kbr-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def _candidates_vabb(threshold: float, years: list[int] | None = None) -> None:
    from collections import Counter

    from bhb.vabb import load
    from bhb.vabb_candidates import CANDIDATE_YEARS, TEST_YEARS, TRAIN_YEARS, by_language, candidate_row, candidates, known_from, labels, measure, not_in, train

    pubs = load(build_dir() / "external")
    missing = [year for year in years or CANDIDATE_YEARS if not any(pub.year == year for pub in pubs.values())]
    years = [year for year in years or CANDIDATE_YEARS if year not in missing]
    for year in missing:
        print(f"VABB of {year}: in none of the editions in build/external (edition 16 covers 2015–2024)")
    if not years:
        raise SystemExit("no VABB publications of the years asked for; nothing written")
    listed = labels(build_dir() / "identifiers" / "vabb.csv")
    # What the bibliography already knows (authors, journals, series of earlier volumes) is a feature (1 Nov 2026).
    known = known_from(read_jsonl(build_dir() / "records.jsonl"), repo_root() / "data" / "curated" / "journals.csv")
    evaluation, _ = measure(pubs, listed, known)
    model = train(pubs, listed, known)
    out = build_dir() / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    counts, in_crossref = {}, {}
    # One file a year, for review in a Zotero inbox once the Commission's Zotero library is set up (Mike, 11 Nov 2026).
    # Internal: neither the site nor the data release carries the candidates.
    for year in years:
        rows = [candidate_row(pub, score, known) for pub, score in candidates(pubs, model, threshold, known, frozenset(listed), {year})]
        # An article Crossref's list of the year already proposes (bhb candidates crossref) goes in once, from there.
        crossref = [json.loads(line) for name in (f"crossref-{year}", f"crossref-{year}-reviews") if (out / f"{name}.jsonl").exists()
                    for line in (out / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        rows, in_crossref[year] = not_in(rows, crossref)
        counts[year] = {"A": 0, "B": 0, **Counter(row["group"] for row in rows), **by_language(rows)}
        _write_candidates(out, f"vabb-{year}", rows)
    lines = [
        "# VABB-SHW candidates", "",
        f"Measured on {TEST_YEARS.start}–{TEST_YEARS.stop - 1}, the editor's four most recent complete volumes ({evaluation.test} VABB publications, "
        f"{evaluation.test_positive} in the bibliography), trained on {TRAIN_YEARS.start}–{TRAIN_YEARS.stop - 1} ({evaluation.train}, {evaluation.train_positive}).",
        f"Average precision {evaluation.average_precision:.2f}. Precision is a lower bound: a publication the matcher missed, or one the",
        "bibliography should have taken, counts as a false positive.", "",
        *_measure_table(evaluation.rows), "",
        *_language_table(counts), "",
        f"Candidates from a score of {threshold:.2f}, in `vabb-<year>.csv`, `.jsonl` and `.ris` (for review, internal); the publications already "
        "matched to an entry are left out." + (f" Not in VABB's open data yet: {', '.join(map(str, missing))}." if missing else ""),
        *([f"Left out because Crossref's list of the year has the same DOI: "
           + ", ".join(f"{count} of {year}" for year, count in in_crossref.items() if count) + "."] if any(in_crossref.values()) else []),
    ]
    (out / "vabb-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def _identifiers_kbr(offline: bool) -> None:
    import json

    import csv

    from bhb.kbr import books, ermes, keep_previous, match, name_index, write_matches

    records = read_jsonl(build_dir() / "records.jsonl")
    harvest = build_dir() / "external" / "kbr"
    matches, counts = match(records, books(harvest))
    out = build_dir() / "identifiers" / "kbr.csv"
    previous = list(csv.DictReader(out.open(encoding="utf-8"))) if out.exists() else []
    kept = keep_previous(matches, previous, records)
    counts["kept from the last file"] = len(kept)
    matches += kept
    write_matches(out, matches)
    print(f"kbr: {counts} → {out}", flush=True)
    names = name_index(records, books(harvest))
    (build_dir() / "identifiers" / "kbr-names.json").write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    print(f"kbr: {len(names)} family names of the bibliography in KBR → kbr-names.json", flush=True)
    if offline:
        return
    cache = build_dir() / "cache" / "kbr-ermes"
    missing = [found.number for found in matches if not (cache / f"{found.number}.xml.gz").exists()]
    print(f"kbr: fetching {len(missing)} ermes records (one a second)", flush=True)
    for number, kbr_number in enumerate(missing, 1):
        ermes(kbr_number, cache)
        if number % 250 == 0:
            print(f"  {number}", flush=True)


def _identifiers_openlibrary_hosts() -> None:
    import csv
    from collections import Counter

    from bhb.openlibrary import hosts, match

    volumes = hosts(read_jsonl(build_dir() / "records.jsonl"))
    print(f"{len(volumes)} collected volumes of chapters from 1970 on without an ISBN", flush=True)
    out = build_dir() / "identifiers" / "openlibrary-hosts.csv"
    counts: Counter[str] = Counter()
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["volume", "chapters", "accepted", "isbn", "work", "title", "author", "year", "editions", "ours", "theirs"])
        for number, (key, (volume, chapters)) in enumerate(sorted(volumes.items()), 1):
            found = match(volume, build_dir() / "cache" / "openlibrary")
            if found is None:
                counts["no candidate"] += 1
                continue
            counts["isbn" if found.accepted else "none"] += 1
            writer.writerow([key, ";".join(chapters), int(found.accepted), ";".join(found.isbn), found.work, found.title, found.author,
                             found.year, found.editions, found.ours, found.theirs])
            if number % 250 == 0:
                print(f"  {number}", flush=True)
    print(dict(counts), f"→ {out}")


def _identifiers_openlibrary(limit: int | None) -> None:
    import csv
    import random
    from collections import Counter

    from bhb.openlibrary import books, match

    chosen = books(read_jsonl(build_dir() / "records.jsonl"))
    if limit:
        chosen = random.Random(4).sample(chosen, min(limit, len(chosen)))
    print(f"{len(chosen)} books from 1970 on without an ISBN", flush=True)
    out = build_dir() / "identifiers" / ("openlibrary-trial.csv" if limit else "openlibrary.csv")
    counts: Counter[str] = Counter()
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "accepted", "isbn", "work", "title", "author", "year", "editions", "ours", "theirs"])
        for number, record in enumerate(chosen, 1):
            found = match(record, build_dir() / "cache" / "openlibrary")
            if found is None:
                counts["no candidate"] += 1
                continue
            counts["isbn" if found.accepted else "none"] += 1
            writer.writerow([found.record_id, int(found.accepted), ";".join(found.isbn), found.work, found.title, found.author,
                             found.year, found.editions, found.ours, found.theirs])
            if number % 500 == 0:
                print(f"  {number}", flush=True)
    print(dict(counts), f"→ {out}")


def _identifiers_sample(size: int, seed: int) -> None:
    """Printed articles and chapters, the same number from each decade, for an answer key of the OCR years."""
    import random
    from collections import defaultdict

    records = read_jsonl(build_dir() / "records.jsonl")
    by_decade = defaultdict(list)
    for record in records:
        if record.source.startswith("print") and record.role == "entry" and record.type in ("article", "chapter") and record.title and record.year:
            by_decade[record.bgb_year // 10 * 10].append(record)
    rng = random.Random(seed)
    share = size // len(by_decade)
    chosen = [record for decade in sorted(by_decade) for record in rng.sample(by_decade[decade], min(share, len(by_decade[decade])))]
    print(f"{len(chosen)} printed articles and chapters, {share} per decade", flush=True)
    _identifiers_write(chosen, build_dir() / "identifiers" / "print-sample.csv")


def _corrections(command: str) -> None:
    import csv

    from bhb.corrections import apply_corrections, load_corrections, machine_corrections_path, name_corrections_path

    path = build_dir() / "records.jsonl"
    records = read_jsonl(path)
    if command == "names":
        from bhb.name_ocr import kbr_families, proposals

        found = proposals(records, kbr_families(build_dir() / "external" / "kbr"), str(date.today()))
        # A build has already corrected the names of the rows in the file; the printed citation still holds them.
        by_id = {record.id: record for record in records}
        kept = [row for row in load_corrections(name_corrections_path())
                if row["id"] in by_id and row["wrong"] in (by_id[row["id"]].printed or "")]
        rows = sorted({(row["id"], row["wrong"]): row for row in kept + found}.values(), key=lambda row: row["id"])
        with name_corrections_path().open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, ["id", "wrong", "right", "kind", "checked_by", "date", "note"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} names misread by OCR → {name_corrections_path()}")
        return
    if command == "persee":
        from bhb.ocr_compare import compare, correction_rows, vocabulary

        found, tally = compare(records, build_dir() / "persee", vocabulary(record.printed for record in records))
        rows = correction_rows(found, str(date.today()))
        with machine_corrections_path().open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, ["id", "wrong", "right", "kind", "checked_by", "date", "note"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} corrections from {tally['paired']:,} paired entries → {machine_corrections_path()}")
        return
    applied = apply_corrections(records, load_corrections())
    write_jsonl(path, records)
    print(f"{applied} corrections applied → {path}")


def _citations_keys(records: dict) -> tuple[dict, dict]:
    """The pilot's answer keys: per id the fields a Crossref DOI fixes, and the interns' corrected rows."""
    import csv

    from bhb.citations import key_from_crossref
    from bhb.identifiers import candidates

    cache = build_dir() / "cache" / "crossref"
    keys: dict[str, dict] = {}
    for name in ("print-sample.csv", "pilot.csv", "print-pdf.csv", "print-straive.csv"):
        path = build_dir() / "identifiers" / name
        if not path.exists():
            continue
        for row in csv.DictReader(path.open(encoding="utf-8")):
            record = records.get(row["id"])
            if row["accepted"] != "1" or record is None or not record.printed or record.id in keys:
                continue
            found = candidates(record, cache, offline=True)
            item = next((i for i in (found or {}).get("message", {}).get("items", []) if i.get("DOI") == row["doi"]), None)
            if item is not None:
                keys[record.id] = key_from_crossref(item)
    index = {(record.bgb_year, record.print_number): record.id for record in records.values() if record.print_number}
    gold = {index[(row.bgb_year, row.label)]: row for row in load_gold() if (row.bgb_year, row.label) in index}
    return keys, gold


def _citations_pass_size(records: list) -> tuple[int, int]:
    """Entries the full pass parses (printed, without a DOI or VABB match, or a collected volume) and titles it
    translates title only (every other entry)."""
    from bhb.citations import is_collected_volume

    parsed = sum(1 for record in records if record.source.startswith("print") and record.printed and (
        not (record.doi or "vabb" in record.identifiers_from.values()) or is_collected_volume(record.printed)))
    titled = sum(1 for record in records if record.title) - parsed
    return parsed, titled


def _citations_pilot(models: list[str], per_decade: int, seed: int, single: bool, reasoning: str | None, workers: int,
                     provider: str | None = None, xml: bool = False) -> None:
    import csv
    import random
    import time
    from collections import Counter, defaultdict
    from concurrent.futures import ThreadPoolExecutor

    from bhb.textutil import fold
    from bhb.citations import (PROMPT_VERSION, Batch, Item, ask_batch, combined, copied_values, expansion_right, fields_of_answer,
                               fields_of_record, make_batches, markup_of, tidy,
                               missing_translations, provider_for, score, score_gold)

    all_records = read_jsonl(build_dir() / "records.jsonl")
    records = {record.id: record for record in all_records}
    keys, gold = _citations_keys(records)
    journals = {row["id"]: row["title"] for row in csv.DictReader((repo_root() / "data" / "curated" / "journals.csv").open(encoding="utf-8"))}
    batches = make_batches([record for record in all_records if record.source.startswith("print")], journals)
    by_decade: dict[int, list] = defaultdict(list)
    for batch in batches:
        if any(item.id in keys or item.id in gold for item in batch.items):
            by_decade[records[batch.items[0].id].bgb_year // 10 * 10].append(batch)
    rng = random.Random(seed)
    chosen = []
    for decade in sorted(by_decade):
        with_gold = [batch for batch in by_decade[decade] if any(item.id in gold for item in batch.items)]
        rest = [batch for batch in by_decade[decade] if batch not in with_gold]
        chosen += with_gold + rng.sample(rest, min(per_decade, len(rest)))
    if xml:
        marked = markup_of([records[item.id] for batch in chosen for item in batch.items])
        chosen = [Batch(batch.section, batch.before, [Item(item.id, marked.get(item.id, item.printed), item.hints) for item in batch.items],
                        any(item.id in marked for item in batch.items)) for batch in chosen]
    sent = sum(len(batch.items) for batch in chosen)
    examples = {"bhb:1956-7739", "bhb:1977-29963"}  # the prompt's worked examples are not scored
    scored = [item.id for batch in chosen for item in batch.items if (item.id in keys or item.id in gold) and item.id not in examples]
    parsed, titled = _citations_pass_size(all_records)
    print(f"answer keys: {len(keys)} DOI entries, {len(gold)} gold rows; pilot: {len(chosen)} batches, {sent} entries, "
          f"{len(scored)} scored; the full pass parses {parsed} entries and translates {titled} titles alone", flush=True)

    def tally(fields_by_id: dict) -> Counter:
        counts: Counter = Counter()
        for record_id in scored:
            fields = fields_by_id.get(record_id)
            if fields is None:
                continue
            for name, ok in (score(fields, keys[record_id]) if record_id in keys else score_gold(fields, gold[record_id])).items():
                if ok is not None:
                    counts[(("doi" if record_id in keys else "gold"), name, ok)] += 1
        return counts

    parser_tally = tally({record_id: fields_of_record(records[record_id]) for record_id in scored})
    out = build_dir() / "citations"
    out.mkdir(parents=True, exist_ok=True)
    cache = build_dir() / "cache" / "citations"
    summary = []
    for model in models:
        slug = model.replace("/", "_") + f"-v{PROMPT_VERSION}" + (f"-r{reasoning}" if reasoning else "") + ("-xml" if xml else "")
        started = time.monotonic()
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(lambda batch: ask_batch(batch, model, cache, reasoning, provider), chosen))
        wall = time.monotonic() - started
        answers = {record_id: tidy(answer) for found, _ in results for record_id, answer in found.items()}
        replies = [reply for _, more in results for reply in more]
        errors = Counter(reply.error.split(":")[0] for reply in replies if reply.error)
        cost = sum(reply.cost for reply in replies)
        batch_tally = tally({record_id: fields_of_answer(answer) for record_id, answer in answers.items()})
        both_tally = tally({record_id: combined(fields_of_answer(answer), fields_of_record(records[record_id])) for record_id, answer in answers.items()})
        single_tally, single_cost, single_entries = Counter(), 0.0, 0
        if single:
            jobs = []
            for batch in chosen:
                before = batch.before
                for item in batch.items:
                    if item.id in keys or item.id in gold:
                        jobs.append(Batch(batch.section, before, [item], batch.markup))
                    before = item.printed
            with ThreadPoolExecutor(workers) as pool:
                alone = list(pool.map(lambda batch: ask_batch(batch, model, cache, reasoning, provider), jobs))
            single_tally = tally({record_id: fields_of_answer(answer) for found, _ in alone for record_id, answer in found.items()})
            single_cost = sum(reply.cost for _, more in alone for reply in more)
            single_entries = len(jobs)
        per_entry = cost / max(1, len(answers))
        disagree = {"type": 0, "language": 0}
        copied, values, untranslated, ocr = 0, 0, 0, 0
        expanded = Counter()
        by_full = {fold(title): journal_id for journal_id, title in journals.items()}
        with (out / f"answers-{slug}.jsonl").open("w", encoding="utf-8") as handle:
            for record_id, answer in answers.items():
                record = records[record_id]
                found, total = copied_values(answer, record.printed)
                copied, values = copied + found, values + total
                untranslated += missing_translations(answer)
                ocr += len(answer.get("ocr_fixes") or [])
                full = (answer.get("host") or {}).get("title_full")
                if record.type == "article" and record.journal_id in journals:
                    expanded["known"] += 1
                    expanded["known, written out"] += bool(full)
                    expanded["known, right"] += bool(full) and expansion_right(answer, journals[record.journal_id])
                elif record.type == "article" and not record.journal_id:
                    expanded["no journal id"] += 1
                    expanded["no journal id, written out"] += bool(full)
                    expanded["no journal id, a known journal"] += bool(full) and fold(full) in by_full
                disagree["type"] += answer.get("type") != record.type
                if record.language_suggested and answer.get("language") is not None:
                    disagree["language"] += sorted(answer["language"]) != sorted(record.language_suggested)
                handle.write(json.dumps({"id": record_id, "printed": record.printed, "answer": answer}, ensure_ascii=False) + "\n")
        lines = [f"# Citation pilot: {model}{' (vendor mark-up)' if xml else ''}", "",
                 f"{len(chosen)} batches, {len(answers)} of {sent} entries answered; {len(scored)} scored "
                 f"({sum(1 for i in scored if i in keys)} on a DOI, {sum(1 for i in scored if i in gold)} on the gold sheets).",
                 f"Reasoning: {reasoning or 'model default'}. Routing: {provider_for(model, provider)}. Providers: {dict(Counter(r.provider for r in replies if not r.cached))}.",
                 f"Requests: {len(replies)} ({len(replies) - len(chosen)} to redo a batch entry by entry); errors: {dict(errors)}.",
                 f"Cost: ${cost:.4f}, ${per_entry * 1000:.3f} per 1,000 entries; tokens per entry: "
                 f"{sum(r.tokens_in for r in replies) / max(1, len(answers)):.0f} in, {sum(r.tokens_out for r in replies) / max(1, len(answers)):.0f} out "
                 f"({sum(r.tokens_reasoning for r in replies) / max(1, len(answers)):.0f} of them reasoning).",
                 f"Time: {wall:.0f} s for the batches with {workers} at a time; median request "
                 f"{sorted(r.seconds for r in replies)[len(replies) // 2]:.1f} s.",
                 f"Full pass, {parsed:,} entries: about ${per_entry * parsed:,.0f}.",
                 f"Model and parser disagree on the type of {disagree['type']} entries and the local language on {disagree['language']}.",
                 f"Copied values found in the printed text: {copied / max(1, values):.1%} of {values}; translations missing: "
                 f"{untranslated} ({untranslated / max(1, len(answers)):.2f} per entry); OCR fixes proposed: {ocr}.",
                 f"Journal names written out: {expanded['known, written out']} of {expanded['known']} articles of a known journal, "
                 f"{expanded['known, right']} of them the curated name; {expanded['no journal id, written out']} of "
                 f"{expanded['no journal id']} articles without a journal id, {expanded['no journal id, a known journal']} of them a known journal's name.",
                 "", "| Key | Field | Parser | Model, batches | Model + parser | Model, single | Checked |", "|---|---|---:|---:|---:|---:|---:|"]
        rates = {}
        for key_name in ("doi", "gold"):
            for field_name in ("title", "authors", "host", "volume", "issue", "first_page", "year", "book"):
                checked = parser_tally[(key_name, field_name, True)] + parser_tally[(key_name, field_name, False)]
                if not checked:
                    continue
                cells = []
                for counts in (parser_tally, batch_tally, both_tally, single_tally):
                    right, wrong = counts[(key_name, field_name, True)], counts[(key_name, field_name, False)]
                    cells.append(f"{right / (right + wrong):.1%}" if right + wrong else "—")
                rates[(key_name, field_name)] = cells
                lines.append(f"| {key_name} | {field_name} | {' | '.join(cells)} | {checked} |")
        if single:
            lines.append(f"\nSingle entries: {single_entries} requests, ${single_cost:.4f}, "
                         f"${single_cost / max(1, single_entries) * 1000:.3f} per 1,000 entries.")
        (out / f"pilot-{slug}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), flush=True)
        with (out / f"pilot-{slug}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", "key", "field", "parser", "model", "printed"])
            for record_id in scored:
                if record_id not in answers:
                    writer.writerow([record_id, "", "unanswered", "", "", records[record_id].printed])
                    continue
                ours = score(fields_of_record(records[record_id]), keys[record_id]) if record_id in keys else score_gold(fields_of_record(records[record_id]), gold[record_id])
                theirs = score(fields_of_answer(answers[record_id]), keys[record_id]) if record_id in keys else score_gold(fields_of_answer(answers[record_id]), gold[record_id])
                for field_name in ours:
                    if ours[field_name] != theirs[field_name]:
                        writer.writerow([record_id, "doi" if record_id in keys else "gold", field_name, ours[field_name], theirs[field_name], records[record_id].printed])
        total = sum(batch_tally[k] for k in batch_tally if k[2] and k[0] == "doi")
        both = sum(both_tally[k] for k in both_tally if k[2] and k[0] == "doi")
        doi_checked = max(1, sum(n for k, n in batch_tally.items() if k[0] == "doi"))
        summary.append((model + (f", reasoning {reasoning}" if reasoning else "") + (", mark-up" if xml else ""), total / doi_checked, both / max(1, sum(n for k, n in both_tally.items() if k[0] == "doi")), copied / max(1, values), untranslated / max(1, len(answers)),
                        len(answers) / sent, per_entry * 1000, per_entry * parsed, wall))
    lines = ["| Model | DOI fields right | With the parser's where none | Copied as printed | Translations missing per entry | Answered | $ per 1,000 entries | Full pass | Batch time |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    parser_doi = sum(n for k, n in parser_tally.items() if k[2] and k[0] == "doi") / max(1, sum(n for k, n in parser_tally.items() if k[0] == "doi"))
    lines.append(f"| parser | {parser_doi:.1%} | | | | | | | |")
    for model, right, both, verbatim, untranslated, answered, per_thousand, full, wall in summary:
        lines.append(f"| {model} | {right:.1%} | {both:.1%} | {verbatim:.1%} | {untranslated:.2f} | {answered:.1%} | {per_thousand:.3f} | ${full:,.0f} | {wall:.0f} s |")
    print("\n".join(lines))
    with (out / "pilot-summary.md").open("a", encoding="utf-8") as handle:
        handle.write(f"\n## {date.today()} — reasoning {reasoning or 'default'}, {len(chosen)} batches, seed {seed}\n\n" + "\n".join(lines) + "\n")


def _citations_key(models: list[str], variant: str, batch_size: int, split: str, reasoning: str | None, workers: int,
                   provider: str | None) -> None:
    import csv
    import time
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor

    from bhb.citations import (Item, answer_of_record, ask_batch, ask_parse, checked_ocr_fixes, copied_values, draft_hint,
                               load_key, make_batches, score_key, tidy)

    all_records = read_jsonl(build_dir() / "records.jsonl")
    records = {record.id: record for record in all_records}
    key = load_key(repo_root() / "data" / "curated" / "citations" / "key.csv")
    wanted = {record_id for record_id, row in key.items() if split == "all" or row["split"] == split}
    journals = {row["id"]: row["title"] for row in csv.DictReader((repo_root() / "data" / "curated" / "journals.csv").open(encoding="utf-8"))}
    batches = make_batches([record for record in all_records if record.source.startswith("print")], journals, size=batch_size)
    chosen = [batch for batch in batches if any(item.id in wanted for item in batch.items)]
    if variant == "v4-draft":
        for batch in chosen:
            batch.items = [Item(item.id, item.printed, item.hints + [draft_hint(records[item.id])]) for item in batch.items]
    sent = sum(len(batch.items) for batch in chosen)
    parsed, _ = _citations_pass_size(all_records)

    def tally(answers: dict) -> Counter:
        counts: Counter = Counter()
        for record_id in wanted:
            if record_id in answers:
                for name, ok in score_key(answers[record_id], key[record_id]).items():
                    if ok is not None:
                        counts[(name, ok)] += 1
        return counts

    def merged(model: dict, parser: dict) -> dict:
        """The model's fields, with the parser's year where the model gives none: filling other fields from the parser
        brings its errors back (a book's imprint as host)."""
        return dict(model, year=model.get("year") or parser.get("year"))

    parser_answers = {record_id: answer_of_record(records[record_id]) for record_id in wanted}
    parser_tally = tally(parser_answers)
    names = [name for name in ("type", "authors", "editors", "title", "title_translated", "host", "volume", "issue", "first_page",
                               "year", "place", "publisher", "extent", "series", "series_number") if parser_tally[(name, True)] + parser_tally[(name, False)]]
    out = build_dir() / "citations"
    cache = build_dir() / "cache" / "citations"
    rate = lambda counts, name: (lambda r, w: f"{r / (r + w):.1%}" if r + w else "—")(counts[(name, True)], counts[(name, False)])
    overall = lambda counts: sum(n for (name, ok), n in counts.items() if ok) / max(1, sum(counts.values()))
    rows = []
    for model in models:
        label = f"{model.split('/')[-1]} {variant} b{batch_size}" + (f" r-{reasoning}" if reasoning else "")
        ask = (lambda batch: ask_batch(batch, model, cache, reasoning, provider)) if variant == "v3" else \
              (lambda batch: ask_parse(batch, model, cache, reasoning, provider, draft=variant == "v4-draft"))
        started = time.monotonic()
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(ask, chosen))
        wall = time.monotonic() - started
        answers = {record_id: tidy(answer, records[record_id].printed, records[record_id].bgb_year)
                   for found, _ in results for record_id, answer in found.items()}
        replies = [reply for _, more in results for reply in more]
        cost = sum(reply.cost for reply in replies)
        model_tally = tally(answers)
        with (out / f"key-{split}-{label.replace(' ', '-')}.jsonl").open("w", encoding="utf-8") as handle:
            for record_id in sorted(wanted & set(answers)):
                handle.write(json.dumps({"id": record_id, "score": score_key(answers[record_id], key[record_id]),
                                         "answer": answers[record_id], "parser": parser_answers[record_id]}, ensure_ascii=False) + "\n")
        both_tally = tally({record_id: merged(answers[record_id], parser_answers[record_id]) for record_id in wanted if record_id in answers})
        invented = sum(1 for record_id, answer in answers.items() if (lambda f: f[0] < f[1])(copied_values(answer, records[record_id].printed)))
        proposed = sum(len(answer.get("ocr_fixes") or []) for answer in answers.values())
        kept = sum(len(checked_ocr_fixes(answer, records[record_id].printed)) for record_id, answer in answers.items())
        per_entry = cost / max(1, len(answers))
        rows.append((label, model_tally, both_tally, len([i for i in wanted if i in answers]), len(answers) / sent, invented / max(1, len(answers)),
                     proposed, kept, per_entry, wall, Counter(r.error.split(":")[0] for r in replies if r.error)))
        print(f"{label}: {len(answers)} of {sent} answered, ${cost:.4f}, {wall:.0f} s", flush=True)
    lines = [f"# Hand-checked key, {split} ({len(wanted)} entries), {date.today()}", "",
             "| Field | Parser | " + " | ".join(f"{row[0]} | + parser's year" for row in rows) + " |",
             "|---|---:|" + "---:|---:|" * len(rows)]
    for name in names:
        lines.append(f"| {name} | {rate(parser_tally, name)} | " + " | ".join(f"{rate(row[1], name)} | {rate(row[2], name)}" for row in rows) + " |")
    lines.append(f"| **all fields** | **{overall(parser_tally):.1%}** | " + " | ".join(f"**{overall(row[1]):.1%}** | **{overall(row[2]):.1%}**" for row in rows) + " |")
    lines += ["", "| Variant | Key entries answered | All answered | Entries with a value not in the text | OCR fixes proposed / kept by the rule | $ per 1,000 | Full pass | Time | Errors |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for label, _, _, scored, answered, invented, proposed, kept, per_entry, wall, errors in rows:
        lines.append(f"| {label} | {scored} | {answered:.1%} | {invented:.1%} | {proposed} / {kept} | {per_entry * 1000:.3f} | ${per_entry * parsed:,.0f} | {wall:.0f} s | {dict(errors)} |")
    text = "\n".join(lines) + "\n"
    print(text)
    with (out / "key-summary.md").open("a", encoding="utf-8") as handle:
        handle.write("\n" + text)


def _citations_run(model: str, years: list[int] | None, workers: int, translate: bool, dry_run: bool = False,
                   everything: bool = False, retry_unanswered: bool = False) -> None:
    """The full pass (§5c): the printed entries without a DOI or VABB match, and every collected volume, parsed by
    prompt v4 in batches of ten with the rules after it; then every title translated, the parsed ones from the
    model's title. Every answer is cached, so the run resumes where it stopped; it stops when the key runs out.
    Writes answers.jsonl, translations.jsonl, review.csv and report.md to build/citations/run/ (or run-<years>/);
    nothing in the records changes yet. A title translated in the previous run from the same text keeps that
    translation, already checked; only the others are translated and checked. ``dry_run`` sends nothing: it counts
    what the cache holds and what would be asked, and writes to run-dry/."""
    import csv
    import shutil
    import threading
    import time
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from bhb import citations
    from bhb.citations import (PARSE_VERSION, Batch, Item, ask_parse, ask_titles, born_digital, checked_ocr_fixes, copied_values, credit,
                               behind_catalogue, is_collected_volume, known_unanswered, make_batches, parsed_by_pass,
                               previous_answers, previous_translations, printed_key, tidy, title_request_cached)

    citations.OFFLINE = dry_run
    from bhb.ocr_compare import vocabulary

    all_records = read_jsonl(build_dir() / "records.jsonl")
    # The requests carry the local language step's reading as a hint, so the cached answers are found only with it.
    if not any(record.language_suggested for record in all_records if parsed_by_pass(record)):
        raise SystemExit("citations run: no entry has a suggested language; run `bhb language apply` first, or every "
                         "request differs from the cached ones and is paid for again")
    records = {record.id: record for record in all_records}
    wanted = lambda record: (not years or record.bgb_year in years) and not behind_catalogue(record)
    to_parse = {record.id for record in all_records if parsed_by_pass(record) and record.printed and wanted(record) and (
        not (record.doi or "vabb" in record.identifiers_from.values()) or is_collected_volume(record.printed))}
    journals = {row["id"]: row["title"] for row in csv.DictReader((repo_root() / "data" / "curated" / "journals.csv").open(encoding="utf-8"))}
    run_dir = build_dir() / "citations" / ("run" if not years else "run-" + "-".join(map(str, years)))
    # An answer made from the same printed text is kept, as a translation is; only the other entries are asked.
    texts = {record.id: printed_key(record.printed) for record in all_records if record.printed}
    kept = {} if everything else {record_id: row for record_id, row in previous_answers(run_dir / "answers.jsonl", model, PARSE_VERSION).items()
                                  if texts.get(record_id) == row["printed"]}
    silent = {} if everything or retry_unanswered else known_unanswered(run_dir / "unanswered.jsonl")
    ask = {record_id for record_id in to_parse if record_id not in kept and silent.get(record_id) != texts[record_id]}
    batches = []
    for batch in make_batches([record for record in all_records if parsed_by_pass(record) and wanted(record)], journals):
        items = [item for item in batch.items if item.id in ask]
        if items:
            batches.append(Batch(batch.section, batch.before, items))
    out = run_dir.with_name(run_dir.name + "-dry") if dry_run else run_dir
    out.mkdir(parents=True, exist_ok=True)
    cache = build_dir() / "cache" / "citations"
    left = credit()
    print(f"{len(to_parse):,} entries of the pass: {len(to_parse & set(kept)):,} with an answer from the same text, "
          f"{sum(1 for i in to_parse - set(kept) if i not in ask):,} without an answer when asked before, "
          f"{len(ask):,} to parse in {len(batches):,} batches; {model}, prompt v{PARSE_VERSION}; "
          f"credit left: {'no limit' if left is None else f'${left:.2f}'}", flush=True)
    stop = threading.Event()
    lock = threading.Lock()
    spent = Counter()

    def run(jobs, ask, label):
        results, started, done = [], time.monotonic(), 0
        with ThreadPoolExecutor(workers) as pool:
            futures = {pool.submit(lambda job: None if stop.is_set() else ask(job), job): job for job in jobs}
            for future in as_completed(futures):
                result = future.result()
                done += 1
                if result is None:
                    continue
                results.append((futures[future], result))
                replies = result[1] if isinstance(result[1], list) else [result[1]]
                with lock:
                    spent[label] += sum(reply.cost for reply in replies)
                    spent["requests"] += sum(1 for reply in replies if not reply.cached)
                if any((reply.error or "").startswith("HTTP 401") for reply in replies) and not stop.is_set():
                    stop.set()
                    print("OpenRouter refuses the key (HTTP 401: wrong or expired). Stopping; put a working key in "
                          "OPENROUTER_API_KEY and run again — the cache keeps every answer.", flush=True)
                if any((reply.error or "").startswith("HTTP 402") for reply in replies) and not stop.is_set():
                    stop.set()
                    print("OpenRouter refuses payment (HTTP 402): either the key's limit is reached or the account's credit is used up "
                          "(credit is shared by every key of the account). Stopping; top up or raise the limit and run again — "
                          "the cache keeps every answer.", flush=True)
                if done % 200 == 0 or done == len(jobs):
                    rate = done / max(1.0, time.monotonic() - started)
                    print(f"  {label}: {done:,}/{len(jobs):,}, ${spent[label]:.2f}, {(len(jobs) - done) / rate / 60:.0f} min to go", flush=True)
        return results

    parsed = run(batches, lambda batch: ask_parse(batch, model, cache), "parse")
    if dry_run:
        print(f"dry run: {spent['requests']:,} parse requests not in the cache (not sent)", flush=True)
    counts = vocabulary(record.printed for record in all_records)
    answers = {record_id: row["answer"] for record_id, row in kept.items()}
    # Asked and not answered: every reply of the batch came, none of them a refusal, and the entry was not in it.
    silent = {record_id: key for record_id, key in silent.items() if texts.get(record_id) == key}
    for batch, (found, replies) in parsed:
        if not any((reply.error or "").startswith(("HTTP", "offline")) for reply in replies):
            silent.update({item.id: texts[item.id] for item in batch.items if item.id not in found})
        for record_id, answer in found.items():
            silent.pop(record_id, None)
            record = records[record_id]
            answer = tidy(answer, record.printed, record.bgb_year)
            answer["ocr_fixes"] = [] if born_digital(record) else checked_ocr_fixes(answer, record.printed, counts)
            answers[record_id] = answer
    review = Counter()
    if (out / "answers.jsonl").exists():
        shutil.copyfile(out / "answers.jsonl", out / "answers.previous.jsonl")
    with (out / "unanswered.jsonl").open("w", encoding="utf-8") as handle:
        for record_id in sorted(silent):
            handle.write(json.dumps({"id": record_id, "printed": silent[record_id]}) + "\n")
    with (out / "answers.jsonl").open("w", encoding="utf-8") as handle, (out / "review.csv").open("w", encoding="utf-8", newline="") as sheet:
        writer = csv.writer(sheet)
        writer.writerow(["id", "reason", "detail", "printed"])
        for record_id in sorted(to_parse):
            record = records[record_id]
            answer = answers.get(record_id)
            if answer is None:
                writer.writerow([record_id, "unanswered", "", record.printed]); review["unanswered"] += 1
                continue
            handle.write(json.dumps({"id": record_id, "model": model, "prompt": PARSE_VERSION, "printed": texts[record_id], "answer": answer},
                                    ensure_ascii=False) + "\n")
            found, total = copied_values(answer, record.printed)
            reasons = []
            if found < total:
                reasons.append(("a value not in the printed text", f"{total - found} of {total}"))
            if answer.get("type") != record.type:
                reasons.append(("type differs from the parser", f"{record.type} → {answer.get('type')}"))
            if record.language_suggested and sorted(answer.get("language") or []) != sorted(record.language_suggested):
                reasons.append(("language differs from the local step", f"{'+'.join(record.language_suggested)} → {'+'.join(answer.get('language') or [])}"))
            for fix in answer["ocr_fixes"]:
                reasons.append(("OCR fix proposed", f"{fix['printed']} → {fix['corrected']}"))
            for reason, detail in reasons:
                writer.writerow([record_id, reason, detail, record.printed]); review[reason] += 1
        # An entry that has left the pass (it got a DOI, or was linked to the catalogue) keeps its answer too.
        for record_id in sorted(set(kept) - to_parse):
            handle.write(json.dumps(kept[record_id], ensure_ascii=False) + "\n")
    translated = {}
    if translate and not stop.is_set():
        items = []
        for record in all_records:
            if not wanted(record):
                continue
            answer = answers.get(record.id)
            title, subtitle, bracketed = (answer.get("title"), answer.get("subtitle"), answer.get("title_translated")) if answer else \
                                         (record.title, record.subtitle, record.title_translated)
            if title:
                items.append(Item(record.id, ": ".join(part for part in (title, subtitle) if part) + (f" [{bracketed}]" if bracketed else ""),
                                  list(record.language_suggested)))
        # A title translated before from the same text keeps its translation (checked then; a language read otherwise
        # now changes only which translation the rules drop, and the title is the same); only the
        # others are asked. Requests go 25 titles at a time, so one title added early on would change every later
        # request and miss the cache.
        previous = previous_translations(run_dir / "translations.jsonl")
        sources = {item.id: (item.printed, item.hints) for item in items}
        for item in items:
            row = previous.get(item.id)
            if row is not None and row["source"] == item.printed:
                translated[item.id] = {code: row.get(code) for code in ("nl", "fr", "en")}
        new = [item for item in items if item.id not in translated]
        groups = [new[start:start + 25] for start in range(0, len(new), 25)]
        print(f"{len(items):,} titles: {len(translated):,} translated before from the same text, "
              f"{len(new):,} to translate in {len(groups):,} requests", flush=True)
        if dry_run:
            print(f"dry run: nothing sent; {sum(1 for group in groups if title_request_cached(group, model, cache)):,} "
                  f"of the {len(groups):,} requests are in the cache", flush=True)
            return
        done = run(groups, lambda group: ask_titles(group, model, cache), "translate")
        for _, (found, _) in done:
            translated.update(found)
        missing = [item for item in new if item.id not in translated or any(
            code not in item.hints and not translated[item.id].get(code) for code in ("nl", "fr", "en"))]
        if missing and not stop.is_set():
            for _, (found, _) in run([[item] for item in missing], lambda group: ask_titles(group, model, cache), "translate again"):
                for record_id, title in found.items():
                    translated[record_id] = {code: (translated.get(record_id) or {}).get(code) or title.get(code) for code in ("nl", "fr", "en")}
        # An entry that has left the pass (it got a DOI, or was linked to the catalogue) keeps its translation, as it
        # keeps its answer (13 Dec 2026: 600 entries lost theirs).
        for record_id, row in previous.items():
            if record_id in records and record_id not in sources:
                translated[record_id] = {code: row.get(code) for code in ("nl", "fr", "en")}
                sources[record_id] = (row["source"], row.get("languages") or [])
        if (out / "translations.jsonl").exists():
            shutil.copyfile(out / "translations.jsonl", out / "translations.previous.jsonl")
        with (out / "translations.jsonl").open("w", encoding="utf-8") as handle:
            for record_id, title in translated.items():
                text, languages = sources[record_id]
                handle.write(json.dumps({"id": record_id, "model": model, **title, "source": text, "languages": languages},
                                        ensure_ascii=False) + "\n")
        # Every new translation is judged, and a wrong one made again for its title alone (plan §4h): within a
        # request of 25 the model sometimes gave a title its neighbour's translation. The ones kept were judged before.
        if not stop.is_set() and new:
            from bhb.translation_check import run as check_translations

            check_translations(out, build_dir() / "records.jsonl", build_dir() / "cache" / "translation-check", workers=workers,
                               only={item.id for item in new})
    lines = [f"# Citation pass ({date.today()}, {model}, prompt v{PARSE_VERSION})", "",
             f"Parsed: {len(to_parse & set(answers)):,} of {len(to_parse):,} entries, {len(ask):,} of them asked in {len(batches):,} batches, ${spent['parse']:.2f}.",
             f"Translated: {len(translated):,} titles, ${spent['translate'] + spent['translate again']:.2f}.",
             f"New requests: {spent['requests']:,}." + (" Stopped: OpenRouter refused the key or payment." if stop.is_set() else ""),
             "", "Review list (review.csv):", *[f"- {reason}: {n:,}" for reason, n in review.most_common()]]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if stop.is_set():
        # What was answered is kept; the chain must not go on to publish a half-made pass.
        raise SystemExit("citations run: stopped, OpenRouter refused the requests (see above)")


def _citations_ocr(model: str, size: int, seed: int, workers: int) -> None:
    """The model's OCR fixes against a second digitisation: STRAIVE and Persée read 1960–63 and 1966–69 apart."""
    import csv
    import random
    from collections import Counter, defaultdict
    from concurrent.futures import ThreadPoolExecutor

    from bhb.citations import ask_parse, checked_ocr_fixes, make_batches
    from bhb.ocr_compare import compare, key, persee_entries, vocabulary, words

    all_records = read_jsonl(build_dir() / "records.jsonl")
    records = {record.id: record for record in all_records}
    persee_dir = build_dir() / "persee"
    counts = vocabulary(record.printed for record in all_records)
    found, tally = compare(all_records, persee_dir, counts)
    out = build_dir() / "citations"
    with (out / "persee-differences.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "straive", "persee", "verdict", "pdf_page"])
        for difference in found:
            writer.writerow([difference.record_id, difference.straive, difference.persee, difference.verdict, difference.page])
    by_entry: dict[str, list] = defaultdict(list)
    for difference in found:
        by_entry[difference.record_id].append(difference)
    persee = {}
    for year in (1960, 1961, 1962, 1963, 1966, 1967, 1968, 1969):
        for number, (text, page) in persee_entries(persee_dir / f"BGB_{year}.xml").items():
            persee[(year, number)] = (text, page)
    paired = {record.id for record in all_records if record.source == "print-straive" and (record.bgb_year, record.print_number) in persee}
    journals = {row["id"]: row["title"] for row in csv.DictReader((repo_root() / "data" / "curated" / "journals.csv").open(encoding="utf-8"))}
    batches = [batch for batch in make_batches([r for r in all_records if r.source.startswith("print")], journals)
               if all(item.id in paired for item in batch.items)]
    chosen = random.Random(seed).sample(batches, min(size, len(batches)))
    cache = build_dir() / "cache" / "citations"
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda batch: ask_parse(batch, model, cache), chosen))
    answers = {record_id: answer for found_, _ in results for record_id, answer in found_.items()}
    cost = sum(reply.cost for _, replies in results for reply in replies)
    verdicts = {"proposed": Counter(), "kept by the rule": Counter()}
    examples = []
    for record_id, answer in answers.items():
        record = records[record_id]
        text, page = persee[(record.bgb_year, record.print_number)]
        other = {key(word) for word in words(text)}
        differences = by_entry.get(record_id, [])
        kept = checked_ocr_fixes(answer, record.printed, counts)
        for fix in answer.get("ocr_fixes") or []:
            wrong, right = key(fix.get("printed") or ""), key(fix.get("corrected") or "")
            if any(wrong and wrong in key(d.straive) and right and key(d.persee).find(right) >= 0 for d in differences):
                verdict = "confirmed by Persée"
            elif wrong and wrong in other:
                verdict = "contradicted: Persée reads the same"
            else:
                verdict = "unresolved"
            verdicts["proposed"][verdict] += 1
            if fix in kept:
                verdicts["kept by the rule"][verdict] += 1
            examples.append([record_id, fix.get("printed"), fix.get("corrected"), verdict, fix in kept, page])
    errors = [d for record_id in answers for d in by_entry.get(record_id, []) if d.verdict == "persee"]
    caught = sum(1 for d in errors if any(key(fix.get("printed") or "") and key(fix.get("printed") or "") in key(d.straive)
                                          for fix in answers[d.record_id].get("ocr_fixes") or []))
    with (out / "persee-ocr-fixes.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "printed", "corrected", "verdict", "kept_by_rule", "pdf_page"])
        writer.writerows(examples)
    lines = [f"# STRAIVE and Persée, 1960–63 and 1966–69 ({date.today()})", "",
             f"Entries paired by print number: {tally['paired']:,} ({tally['words']:,} words); not in Persée {tally['not in Persée']}, "
             f"too far apart to compare {tally['too far apart']}.",
             f"Words read differently: {tally['persee'] + tally['straive'] + tally['undecided']:,}. Decided by the word list for "
             f"Persée (an OCR error in STRAIVE) {tally['persee']}, for STRAIVE {tally['straive']}, undecided {tally['undecided']:,}.",
             f"All differences: {out / 'persee-differences.csv'}.", "",
             f"## The model's OCR fixes ({model}, prompt v4, {len(chosen)} batches, {len(answers)} entries, ${cost:.3f})", "",
             "| Fix | Proposed | Kept by the rule (with word counts) |", "|---|---:|---:|"]
    for verdict in ("confirmed by Persée", "contradicted: Persée reads the same", "unresolved"):
        lines.append(f"| {verdict} | {verdicts['proposed'][verdict]} | {verdicts['kept by the rule'][verdict]} |")
    lines += ["", f"STRAIVE errors in these entries that the word list decides for Persée: {len(errors)}; the model proposed a fix for {caught}.",
              f"Fixes: {out / 'persee-ocr-fixes.csv'}."]
    text = "\n".join(lines) + "\n"
    (out / "persee-ocr.md").write_text(text, encoding="utf-8")
    print(text)


def _citations_translate(models: list[str], per_language: int, seed: int, reasoning: str | None, workers: int,
                         provider: str | None = None) -> None:
    import csv
    import random
    import re
    import time
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor

    from bhb.citations import Item, ask_titles

    all_records = read_jsonl(build_dir() / "records.jsonl")
    rng = random.Random(seed)
    terms = re.compile(r"costume|coutum|échevin|schepen|mainmorte|dode hand|keure|leenhof|cijns|tonlieu|baljuw|bailli|ambacht|métier|gilde|heerlijkheid|seigneurie", re.IGNORECASE)
    # The plan's check (§5c): 50 titles per language pair, historical terms among them. Titles in one language only,
    # so that every translation has one source.
    by_language: dict[str, list] = {}
    for record in all_records:
        if record.title and len(record.language_suggested) == 1:
            language = record.language_suggested[0] if record.language_suggested[0] in ("nl", "fr", "en", "de") else "other"
            by_language.setdefault(language, []).append(record)
    sizes = {"nl": per_language, "fr": per_language, "en": per_language // 2, "de": per_language // 2, "other": per_language // 5}
    chosen = [record for language in sizes for record in rng.sample(by_language[language], sizes[language])]
    seen = {record.id for record in chosen}
    chosen += rng.sample([record for language in ("nl", "fr") for record in by_language[language]
                          if record.id not in seen and terms.search(record.title)], per_language)
    items = [Item(record.id, ": ".join(part for part in (record.title, record.subtitle) if part)
                  + (f" [{record.title_translated}]" if record.title_translated else ""), list(record.language_suggested)) for record in chosen]
    groups = [items[start:start + 25] for start in range(0, len(items), 25)]
    parsed, titled = _citations_pass_size(all_records)
    out = build_dir() / "citations"
    out.mkdir(parents=True, exist_ok=True)
    cache = build_dir() / "cache" / "citations"
    for model in models:
        slug = model.replace("/", "_")
        started = time.monotonic()
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(lambda group: ask_titles(group, model, cache, reasoning, provider), groups))
        found = {record_id: title for answers, _ in results for record_id, title in answers.items()}
        replies = [reply for _, reply in results]
        # A title whose batch failed, or that lacks a translation it needs, is asked again alone.
        needs = lambda item: [code for code in ("nl", "fr", "en") if code not in item.hints and not (found.get(item.id) or {}).get(code)]
        again = [item for item in items if needs(item)]
        with ThreadPoolExecutor(workers) as pool:
            alone = list(pool.map(lambda item: ask_titles([item], model, cache, reasoning, provider), again))
        for answers, reply in alone:
            replies.append(reply)
            for record_id, title in answers.items():
                found[record_id] = {code: (found.get(record_id) or {}).get(code) or title.get(code) for code in ("nl", "fr", "en")}
        wall = time.monotonic() - started
        cost = sum(reply.cost for reply in replies)
        per_title = cost / max(1, len(found))
        missing = sum(len(needs(item)) for item in items)
        with (out / f"translate-{slug}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", "language", "title", "editors_translation", "nl", "fr", "en"])
            for record, item in zip(chosen, items):
                answer = found.get(record.id) or {}
                writer.writerow([record.id, "+".join(record.language_suggested), ": ".join(part for part in (record.title, record.subtitle) if part),
                                 record.title_translated or "", answer.get("nl") or "", answer.get("fr") or "", answer.get("en") or ""])
        lines = [f"# Title translations: {model}", "",
                 f"{len(found)} of {len(items)} titles answered in {len(replies)} requests ({len(again)} asked again alone); "
                 f"errors: {dict(Counter(r.error.split(':')[0] for r in replies if r.error))}.",
                 f"Cost ${cost:.4f}, ${per_title * 1000:.3f} per 1,000 titles; tokens per title "
                 f"{sum(r.tokens_in for r in replies) / max(1, len(found)):.0f} in, {sum(r.tokens_out for r in replies) / max(1, len(found)):.0f} out "
                 f"({sum(r.tokens_reasoning for r in replies) / max(1, len(found)):.0f} reasoning); {wall:.0f} s.",
                 f"Translations still missing: {missing}.",
                 f"Every title of the bibliography ({parsed + titled:,}): about ${per_title * (parsed + titled):,.0f}.",
                 f"Sheet: {out / f'translate-{slug}.csv'}."]
        (out / f"translate-{slug}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), flush=True)


def _identifiers_write(sample, out: Path, offline: bool = False, kept: list[dict] | None = None) -> None:
    import csv
    from collections import Counter

    from bhb.identifiers import run

    by_id = {record.id: record for record in sample}
    matches = run(sample, build_dir() / "cache" / "crossref", progress=lambda n: print(f"  {n}", flush=True), offline=offline)
    out.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter[tuple[str, str, bool]] = Counter()
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        fields = ["id", "source", "type", "year", "host", "accepted", "doi", "title", "author", "year_ok", "container", "page", "ours", "theirs", "their_container"]
        writer.writerow(fields)
        for row in kept or []:
            writer.writerow([row.get(field) or "" for field in fields])
        for match in matches:
            record = by_id[match.record_id]
            counts[(record.source, record.type, match.accepted)] += 1
            writer.writerow([match.record_id, record.source, record.type, record.year or "", record.host.title if record.host else "",
                             int(match.accepted), match.doi or "",
                             *(match.score.get(key, "") for key in ("title", "author", "year", "container", "page")),
                             match.our_title, match.their_title, match.their_container])
    for (source, kind, accepted), n in sorted(counts.items()):
        print(f"{source:14} {kind:8} {'DOI' if accepted else 'none':4} {n}")
    print(f"identifiers → {out}")
