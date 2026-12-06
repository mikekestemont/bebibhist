# Implementation plan — phase 2: one categorisation, public on GitHub Pages

Version 1.0 — 11 October 2026. Product owner: Mike Kestemont. This plan follows a review of the working tree at
commit `d72e830`. It replaces the line "category crosswalk postponed" in the internal project plan and the non-goal "fine-grained
mapping of old sections onto modern BHB codes" in `docs/PROTOTYPE_SPEC.md` §7. Everything else in those two files
still holds.

**Status, 30 October 2026.** Phases A–E are built and deployed (latest data release `data-2026-10-30`). E8 is
built on embeddings instead of the TF-IDF sketch below; see `docs/SEMANTIC_INDEX_PROPOSAL.md`. Fixes made after
this plan (optional function words in search, collected volumes split into their contributions, series, editors,
ranking) are recorded in `docs/DECISIONS.md`. Still open: the review of `heading_crosswalk.csv`, the gold pass, and
theme coverage below the 90 % target. Next proposals: `docs/IDENTIFIER_PROPOSAL.md` (DOIs, ISBNs, ISSNs). After this phase:
`docs/MAINTENANCE_PLAN.md` (phase 3, proposed 10 Nov 2026: MODS master files corrected in place, yearly Zotero
intake and Zenodo releases).

**Principles (Mike, 1 Nov 2026).** The project follows the principles of *minimal computing*: a static site, no
server or database to keep running, indexes built once and served as files, few dependencies, and every step
reproducible from the raw inputs on one laptop, so the bibliography stays cheap to host and easy to hand over. And it
integrates as much as it can with other open datasets, rather than rebuilding what they hold: identifiers and links
from Crossref, OpenAlex, ORCID, VABB-SHW, Open Library, KBR's Belgian Bibliography, ISSN and, later, Wikidata and
PeriodO, each credited and each value marked as machine-derived, while the bibliography's own records stay open in
return (CC BY-NC-SA 4.0, yearly releases).

**Principle for this phase:** keep it light. One static site, one CI workflow, two small curated CSV files, one
small local classifier. No server, no new front-end framework, no LLM API (since 31 Oct, one exception: the citation clean-up pass, see
`AGENTS.md` and `docs/DECISIONS.md`).

---

## 0. What the review found (verified on `build/records.jsonl`, 11 Oct 2026)

| # | Finding | Effect |
|---|---|---|
| 1 | The site's "Theme" is `section_path[-1]`. V-Smart records have no `section_path`. | All ≈46,000 records of 2009–2017 show no theme. Their `bhb_codes` (with FR/NL labels in `build/bhb_codes.json`) are never shown. |
| 2 | `bhb/sections.py`: an unnumbered heading becomes a child of the *previous heading*, not of the previous *numbered* heading (its own docstring says the latter). | Sibling headings stack up: 37 % of print entries have a path deeper than 6 levels (maximum 27). Example: 1955, "La dynastie… > La politique intérieure > Les mouvements ouvriers > … > L'Expansion coloniale". |
| 3 | A single `I.` is read as Part I unless the previous capital letter is `H.`. | "I. Brabant, Limbourg, Outre-Meuse, Malines" (a regional sub-section) is a top-level part in 1972, 1973 and 1990. ≈3,900 entries get period `aux` (auxiliary sciences). |
| 4 | "(Voir aussi – Zie ook: 8447)" lines are pushed as headings. | Wrong paths for 2.3 % of print entries. They are really *secondary categories* for the entries they list, and that is lost. |
| 5 | The 2008 PDF reader takes some citations for headings ("XI. 2004. Bruxelles; Brussel, Institut historique …", "V. Dhondt. Memorial Volume …"). | ≈2,300 of 3,454 entries in 2008 sit under a wrong heading; 1,002 have no period. |
| 6 | `is_cross_listing` is never true (0 in every year of `build/ingest_report.md`). | The cross-listing signal described in the internal project plan §1 is unused. Check whether detection or the report is wrong. |
| 7 | 1993–2007 headings use the modern numbering. Codes rebuilt from the heading numbers agree with the label in `build/scheme.json` for 81–100 % of entries, but only 50–76 % reach depth ≥ 3 (because of #2 and #4). For 1990 the numbers also match a code while the label does not (7 % agreement). | Numbers alone cannot be trusted. Every number-derived code must be checked against the label. |
| 8 | Places, language, similar items, PDF page links for 1952–2007: 0 % coverage. | Not part of this phase (see §6). |
| 9 | Site assets and Pagefind are loaded from absolute paths (`/pagefind/pagefind.js`, `/crh-logo.svg`, `/marks/…`); `vite.config.ts` sets no `base`. | Search and images break under `https://mikekestemont.github.io/bebibhist/`. |
| 10 | The Pagefind index is ≈175 MB in ≈180,000 files (one fragment per record). `du` shows 756 MB because of block size. | Fine for Pages (1 GB limit). It must never be committed: deploy as a Pages artifact from CI. |
| 11 | `index.html` loads the Commission's Adobe Typekit kit (`zzy3ddc`). | Kits only serve registered domains, so github.io falls back silently; using another organisation's kit is also a licence question. |
| 12 | The GitHub repository is **private**. | Pages on a private repository needs a paid plan. Mike decides. |
| 13 | Dead weight: `bench/` (sql.js-httpvfs, rejected), `pipeline/bhb/bench.py`, `build/bench` (657 MB local), an empty untracked `package-lock.json` at the root. The index in `site/public/pagefind` is older than the code (the internal project plan §9, item 1). | Clutter; stale search results. |

---

## 1. Phase A — Deployable on GitHub Pages (≈1 day)

A1. **Relative base.** Set `base: "./"` in `site/vite.config.ts`. Load every asset through
`import.meta.env.BASE_URL` (Pagefind: `` `${import.meta.env.BASE_URL}pagefind/pagefind.js` ``; crest and marks the
same way). Hash routing means the document is always `index.html`, so a relative base works at any sub-path and on a
later custom domain. Check with `npm run build && npx vite preview --base /bebibhist/`.

A2. **Fonts.** Remove the Typekit `<script>` from `site/index.html`. The CSS already has fallback stacks (Palatino /
Georgia for Sabon, Avenir Next Condensed / Arial Narrow for Proxima Nova). Mike asks the Commission whether the
domain may be added to their kit; if yes, it is one line to restore.

A3. **CI workflow** `.github/workflows/pages.yml`, triggered by `workflow_dispatch` and by pushes to `main` that
touch `pipeline/`, `site/`, `data/curated/`, `2023-12-29/`, `exports Rijksarchief/` or `data/interim/`:
1. checkout; `actions/setup-python` (3.12, pip cache); `pip install -e "pipeline[classify]"`;
2. `bhb build` (needs no PDF: `data/interim/print-pdf/*.xml` is committed; the PDF is only used to regenerate it);
3. `actions/setup-node` (22, npm cache); `cd site && npm ci && npm run index && npm run build`;
4. a size check that fails the job if `site/dist` exceeds 900 MB;
5. `actions/upload-pages-artifact` (path `site/dist`) and `actions/deploy-pages`.
Use `concurrency: pages` and the permissions `pages: write`, `id-token: write`. Record the wall time of each step in
the job summary. Never commit `site/public/pagefind` or `site/dist` (already in `.gitignore`).

A4. **Clean-up.** Delete `bench/`, `pipeline/bhb/bench.py`, `pipeline/tests/test_bench.py` and the `bhb bench`
commands; keep `docs/BENCHMARK.md` as the record of why. Delete the empty root `package-lock.json`. In
`docs/PROTOTYPE_SPEC.md`, mark §6.2 (SQLite data layer) and the `bhb export sqlite` step as superseded by Pagefind.

A5. **Rebuild** `bhb build` and the index once, so the site matches the code (the internal project plan §9, item 1).

Done when: `vite preview` under `/bebibhist/` searches, shows the crest and opens a record; the workflow file
passes `actionlint` (or a dry run on a fork/branch); nothing under `build/` or `site/public/pagefind` is tracked.

---

## 2. Phase B — Correct the printed heading tree (1–2 days) — prerequisite for phase C

B1. **Unnumbered headings** (`bhb/sections.py`). An unnumbered heading takes the level *last numbered heading + 1*
and replaces any unnumbered heading already at that level. Fix the docstring/code mismatch. Regression test with the
1955 example above: "L'Expansion coloniale" must be a sibling of "Les mouvements ouvriers", not its grandchild.

B2. **Top-level parts.** A roman numeral is a level-1 part only if its text matches a known part title of that era
(FR or NL, accent-folded): Généralités / Algemeenheden, Bibliographies et sciences auxiliaires, Travaux généraux /
Algemene werken, Histoire par époques / Geschiedenis in tijdvakken, and whatever else the volumes use (list them
from the data and put the list in the code). Otherwise it is the letter `I` at level 2. Test: "I. Brabant,
Limbourg …" in 1972, 1973 and 1990 is level 2.

B3. **"Voir aussi / Zie ook / Cfr." lines** are not headings. Parse the numbers they list, resolve them to ids within
the same BGB year, and give each target a *secondary section*: new field `secondary_sections: list[list[str]]`
(the full path of the section where the pointer stands). Unresolvable numbers get the flag
`see-also-unresolved`.

B4. **2008 PDF headings** (`bhb/ingest/pdf_volume.py`). 2008 uses the modern scheme, so accept a line as a heading
only if its number pattern fits the scheme *and* its text is close to a heading label known from 2005–2007 or
`build/scheme.json` (rapidfuzz `token_set_ratio ≥ 80`, accent-folded). Regenerate
`data/interim/print-pdf/BGB_2008.xml` locally (the PDF is in `data/raw/pdf/`, not in git) and commit it.

B5. **Cross-listings.** Find out why `is_cross_listing` is never true (detection in `bhb/ingest/jats.py:330` or
the counting in `bhb/merge.py`). Fix whichever is wrong, with a test.

B6. **Heading report.** Add to `build/ingest_report.md`, per BGB year: distinct paths, maximum depth, share of
entries with depth > 6, level-1 headings not in the B2 list, share without period. The `bhb build` command prints a
warning when a year has a level-1 heading outside the list or a depth > 8.

B7. Re-run the period rules (`bhb/facets.py`) on the fixed paths. Match `1789` only in a heading that also names an
era (not in any heading that happens to contain a date).

Done when: no year has depth > 8; no level-1 heading is outside the list; the "I. Brabant" entries are no longer
`aux`; 2008 has ≥ 95 % period coverage; tests for B1–B5 pass. **Stop and report the B6 table to Mike before phase C.**

---

## 3. Phase C — One categorisation for all years (≈1 week of work + human review)

### C1. Target vocabulary

The **modern BHB scheme** (the one in V-Smart and printed since 1993) is the only target. Write it as
`data/curated/scheme.csv` (`code, parent, label_fr, label_nl, label_en, source`), seeded from `build/scheme.json`.
That file only holds codes that V-Smart records use (198); add the codes printed in 1993–2007 headings that are
missing (`source = print-1993+`). English labels are drafts written by the agent and marked as such in a `note`
column; the editor or Mike review them. (A SKOS version is a later step.)

### C2. Two uniform facets: period × theme

Every code resolves to a **period** (the 7 existing values; rules already in `bhb/facets.py`) and to one or more
**themes** through `data/curated/theme_map.csv` (`code_prefix, theme`; the longest matching prefix wins). A pytest
checks that every code in `scheme.csv` resolves to at least one theme. Proposed themes (at most 10):

| value | FR | NL | EN | typical codes |
|---|---|---|---|---|
| `reference` | Bibliographies et sciences auxiliaires | Bibliografieën en hulpwetenschappen | Reference and auxiliary sciences | `I.` |
| `general` | Travaux généraux et historiographie | Algemene werken en historiografie | General works and historiography | `II.A`, `II.B`, period headings without a sector |
| `local` | Histoire locale et régionale | Lokale en regionale geschiedenis | Local and regional history | `II.C` (plus the sector theme where the sub-code names one) |
| `political` | Institutions, politique, droit, guerres | Instellingen, politiek, recht, oorlog | Institutions, politics, law and war | sector a; dynasty; military events |
| `economic` | Vie économique | Economisch leven | Economic life | sector b |
| `social` | Histoire sociale et démographie | Sociale geschiedenis en demografie | Social history and demography | sector c; demography |
| `religious` | Vie religieuse et laïcité | Religie en vrijzinnigheid | Religion and secularism | sector d |
| `cultural` | Culture, enseignement, sciences, arts | Cultuur, onderwijs, wetenschap, kunst | Culture, education, science and arts | sector e/f; archaeology |

The sector letters differ between periods (e.g. `III.C.1.b` vs `III.D.2.a` for institutions): map from the labels,
not from the letters. Themes are multi-valued. The editor or Mike review `theme_map.csv` (≈200 rows).

### C3. Record model

Add to `Record` (`bhb/model.py`), keeping `section_path` and `bhb_codes` as they are:

```jsonc
"categories": [
  {"code": "III.D.2.a.", "source": "vsmart",          // vsmart | heading-rule | crosswalk | see-also | classifier
   "confidence": 1.0, "machine": false, "primary": true}
],
"theme": ["political"],           // derived from categories, for the facet
"period": ["contemporary"]        // derived from categories, plus the existing path rules
```

A category may have `code: null` and only a theme (see C6). `machine: true` for anything not set by a person or
by the printed volume itself.

### C4. One heading-level crosswalk for every print year

`bhb categorise draft` writes `data/curated/heading_crosswalk.csv`, one row per **distinct normalised heading
path** (accent-folded, footnote marks, OCR spaces and date ranges like "1789–1972" removed; FR half of a bilingual
heading as key):

`era, heading_key, example_fr, example_nl, years, n_entries, proposed_code, proposed_by, proposal_confidence,
second_code, second_confidence, approved_code, approved_theme, reviewer, note`

- **1993–2008:** `proposed_code` from the heading numbers; `proposed_by = numbers+label` and auto-approved
  (`approved_code` filled, `reviewer = rule`) only if the label agrees (`token_set_ratio ≥ 70` against the scheme
  label). Otherwise `proposed_by = numbers` and it waits for review.
- **1952–1992** (two older schemes, ≈69,000 entries): `proposed_code` from the classifier, aggregated over the
  entries under that heading (C5). The old heading's period (from the fixed path rules) restricts the candidate
  codes to that period.
- Sorted by `n_entries`, descending, so a reviewer can stop once most entries are covered. The file states, at
  the top of a companion `heading_crosswalk.README.md`, how to fill `approved_code` / `approved_theme` and that
  an empty `approved_code` means "not reviewed".
- `bhb categorise draft` never overwrites a filled `approved_*` or `reviewer` cell; it only refreshes proposals.
- Headings that are genuinely broad ("Généralités", "Travaux généraux", a whole region) may be approved with
  `approved_code = BROAD`: their entries are then classified one by one (C6).

### C5. Classifier (local, scikit-learn, no LLM)

- **Input text:** title, subtitle, translated title, host title, note. Not the heading text (it differs per era).
- **Labels:** codes truncated to depth 4 (e.g. `III.D.2.e.`); a class with < 30 training entries is merged into its
  parent.
- **Training data:** V-Smart 2009–2014 + print 1993–2004 with an approved heading code. **Held-out:** V-Smart
  2015–2017 + print 2005–2008 (split by year, so near-duplicates of a series do not leak).
- **Model:** `TfidfVectorizer` (word 1–2-grams, `sublinear_tf`, `min_df=2`) + `TfidfVectorizer` (`char_wb` 3–5)
  in a `FeatureUnion`, then `LogisticRegression` (multinomial, fixed `random_state`). It must train in a few minutes
  on a laptop CPU and in CI. Add `scikit-learn` as the optional extra `classify` in `pipeline/pyproject.toml`.
- **Theme and period probabilities** are the sums of the code probabilities that map to each theme / period.

### C6. Confidence thresholds (required)

A machine value is stored only above a minimum probability; below it, the entry stays unclassified (an explicit
"Not classified / Niet geclassificeerd / Non classé" value in the facet). Nothing is guessed below threshold.

| Level | Rule | Default |
|---|---|---|
| Code from the classifier | `p(code) ≥ τ_code` | τ_code = 0.70 |
| Theme from the classifier (without a code) | `p(theme) ≥ τ_theme` | τ_theme = the smallest value with **≥ 90 % theme precision** on the held-out set, and **never below 0.60** |
| Heading proposal in the crosswalk | mean `p(code)` over the heading's entries ≥ 0.50 and `n_entries ≥ 5`; otherwise the row is left without a proposal | — |
| Unreviewed heading proposal used on the site | only if the heading proposal confidence ≥ 0.80; stored as `source = crosswalk`, `machine = true` | — |

Thresholds live in one place (`bhb/categorise.py` constants, overridable by CLI flags) and are written into the
report. The **held-out set is modern**, so it overstates accuracy on 1952–1992. Add 100 pre-1993 entries with a
`theme` column to the P3 gold sample (`bhb gold sample`); until that sheet is corrected, every pre-1993 machine theme
is shown as "suggested".

### C7. Precedence (first match wins for the primary category; the rest are kept as secondary)

1. `approved_code` / `approved_theme` in the crosswalk (person) or the heading rule with label agreement (1993–2008);
2. V-Smart `bhb_codes`;
3. `see-also` secondary sections, resolved through the same crosswalk (always secondary);
4. unreviewed crosswalk proposal ≥ 0.80 (`machine`);
5. classifier above threshold (`machine`), for entries under `BROAD` or unmapped headings;
6. otherwise unclassified.

### C8. Report

`build/classification_report.md`, per BGB year and source: share with ≥ 1 theme, split by origin (person /
rule / V-Smart / machine), share unclassified, and the held-out precision and coverage at the thresholds used.
Target: **≥ 90 % of entries with a theme in every year, ≤ 25 % of them machine-derived**; report, do not force.

### C9. MODS

One `<classification authority="bhb">` per code; `usage="primary"` on the primary one; machine-derived ones get
`displayLabel="machine-suggested"`. Validate against the MODS 3.8 XSD as before.

---

## 4. Phase D — Site (1–2 days)

D1. Facets: **Period** (fixed) and **Theme** (new) above type. Show the "Not classified" value. Labels in FR/NL/EN
in `site/src/i18n/*.json`. The source and decade filters go (see E3, E4).

D2. Record page: the category label of the most specific known code in the page language, then "Theme as printed:
…" with the printed heading (print entries only). A machine-derived category carries a small "suggested"
(suggéré / voorgesteld) marker with a tooltip that says how it was obtained. V-Smart records now show their
category.

D3. Payload budget: Pagefind loads the filter and sort metadata (≈5 MB today) on the first search. Report its size
after the changes in D1 and E3–E4 (theme and publication year in; source, decade and the BGB-year filter out). Do not
add other filters in this phase. Target ≤ 6 MB.

---

## 4b. Phase E — Search and result list (Mike's requests, 11 Oct 2026)

Several of these follow the BNTL (Bibliografie van de Nederlandse Taal- en Literatuurwetenschap,
https://bntl.flw.uantwerpen.be), a project Mike worked on. Copy the interaction patterns, not the look: our styling
stays.

E1. **Fonts.** Since the Typekit kit was dropped (commit `f8fb9cd`), the fallback stacks resolve to different faces
on Mac, Windows and Android, so the site looks inconsistent. Self-host two open (SIL OFL) families as `woff2` in
`site/public/fonts/`, loaded with `@font-face` and `font-display: swap`, and use them everywhere (headings, body,
citations, buttons, inputs, selects; `font: inherit` already covers form controls):
- **EB Garamond** (regular, italic, semibold) for the citations and headings now set in Sabon. Sabon is a Garamond
  revival, so the tone is kept.
- **Barlow Semi Condensed** (regular, medium, semibold) for the interface now set in Proxima Nova Condensed, and
  **Barlow Condensed** (semibold) for the green menu bar now set in Proxima Nova Extra Condensed.
Subset to Latin + Latin-1 + Latin Extended-A (Dutch, French, German, Latin names); target ≤ 250 KB for all files
together. Keep each licence file next to the fonts. Do not load fonts from Google's CDN (a third-party request on
every visit). If the Commission later registers the domain for their kit, the Typekit names go back in front of these
stacks.

E2. **Sizes.** The main column has become too small: much of it is `0.75rem` on a 14px root (≈10.5px). Leave the
header and footer as they are. In the main column: result citations ≥ 16px, record-page fields ≥ 15px, facet labels
and counts ≥ 14px, small print (counts, sort, pager, export) ≥ 13px. Check at 375px width and at 1440px.

E3. **Publication-year range filter** in the "Refine / Verfijnen / Affiner" column, replacing the decade filter.
- Data: a new Pagefind filter `pubyear` with one value per year. Use the publication year (89 % of entries have
  one). If there is none, or it falls outside 1945–the current year (a few hundred values, mostly editions of old
  sources or parse errors), use the BGB year and mark the record with the flag `year-from-volume`. The record page
  says "year of the volume" in that case.
- Control: two handles on a slider (from / to), plus two number fields where a year can be typed. Above the slider, a
  small histogram of the hit counts per year (or per 2–5 years when narrow), drawn as plain SVG bars from the counts
  Pagefind returns for the `pubyear` filter, like the price histogram on Airbnb. Bars outside the selection are
  greyed out.
- Query: `filters: { pubyear: { any: [from … to] } }`. The range goes into the URL hash, so it survives reloads and
  can be shared. Works without a query text too (`pagefind.search(null, { filters })`).
- The BGB year stays available as a sort order. This replaces the decision that the two chronologies are only sort
  orders.
- Keyboard: arrows move a handle by one year, PageUp/PageDown by ten; both fields have labels.

E4. **Remove the source filter** ("Bron / Source"). The source stays on the record page and in the exports.

E5. **Search field selector.** Next to the search box, a small dropdown: *All text* (default) · *Author* · *Title* ·
*Journal / book* (the host). Pagefind has no fielded search, so add field tokens to the indexed content: every
accent-folded word of the title is also written as `ti_<word>`, every person name as `au_<word>`, every host
title word as `in_<word>` (the index keeps `_` inside words, see `pagefind-entry.json`). A field search rewrites each
query word to its prefixed form. These tokens are never shown, since a result shows the citation from metadata,
not an excerpt. Measure the index growth and report it; if the index grows by more than 50 %, index title words
only for titles and authors only by family name.

E6. **Inline expansion.** Each result gets a chevron on the right (as on the BNTL). Clicking the row or the chevron
opens the record's parsed fields in place, under the citation, with: the category (D2), export and a link to the
permanent record page. (A "Similar publications" button waits for E8.) Only one row is open at a time; `Enter`/`Space` toggle,
and `aria-expanded` is set. The record page stays the permalink.

E7. **Search within results.** A second, smaller box above the list: "Search within these results". It adds words
to the current query (Pagefind matches all words) and keeps the filters. Each refinement is shown as a removable
chip next to the original query, and is kept in the URL hash.

E8. **Similar publications — deferred (Mike, 11 Oct 2026).** Not in the review version; it needs a separate proposal (method, quality check, presentation) before any work. The sketch below is kept only as a starting point for that proposal.

~~Similar publications~~ (replaces the embeddings in `docs/PROTOTYPE_SPEC.md` P4.7 for now). At build time,
in the pipeline (scikit-learn, already a dependency): a TF-IDF matrix over the title, subtitle and translated title
(accent-folded; word 1–2-grams; stop words removed for FR, NL, EN, DE; `min_df=2`). Add the record's theme as one
extra token, so topic counts a little. Compute the top 5 cosine neighbours per record in chunks of sparse matrix
products, excluding the record itself and its cross-listings. **Keep a neighbour only if cosine ≥ 0.30**
(adjust after a spot check of 30 random records, and log the value); a record may have no neighbours, and then the
button is not shown. Store the ids in the record's `similar` field and in the Pagefind metadata. In the browser, the
button fetches those few records by id and lists them inside the expanded row. Call it "Similar publications /
Publications similaires / Gelijkaardige publicaties" with a small icon, not "AI". It must run in a few minutes in
CI; report the time.

E9. **Type icons.** A small inline SVG icon before each result for its type: article, chapter, book, journal issue,
other. One colour, ≈16px, with a text label for screen readers and as a tooltip. No icon font.

E10. **Results per page:** 10 / 20 / 50 / 100 (default 20), next to the sort control, kept in the URL hash.

E11. **Author links.** In an expanded row and on the record page, each person's name is a link that runs an author
search (E5) for that name as printed (family name + initials). A tooltip says that names are matched as written:
namesakes are not separated and spelling variants are not joined. Identifying persons is still a later pass.

Not copied from the BNTL: its background, its Bootstrap look, and the "AI" label.

---

## 4c. Done: a misspelt word finds nothing, fast (found and fixed 1 Nov 2026)

The 1.4 workaround preloads the index chunks of each query word's shorter prefixes (`loadPrefixChunks`). With those
chunks in memory, Pagefind answers a word that is not in the index with every word that shares its prefix: an author
search for "vanthemse" returns 16,638 unrelated hits in 11 s, where the bare search returns none in 0.2 s. Every typo
is affected, on the live site since 30 Oct. It blocked the deploy of 1 Nov (the "did you mean" check timed out on
GitHub's runner). The fix, done: before searching, check each query word against a list of the
index's words (folded as Pagefind folds them, single occurrences included, split as Pagefind splits them); a word
with no match, not even as the start of a word, returns no hits at once, and "did you mean" follows. It must be
tested on the 788 words that fall between two chunks and on the 16 search checks, since a word wrongly judged
unknown would hide valid results.

## 4d. Goal: permalinks that last (Mike, 1 Nov 2026)

Every entry has an id meant to be stable (`bhb:1975-23701`: volume and printed number; `bhb:vs-1228206`: the State
Archives' catalogue id), and its record page serves as its link. Two things keep that link from being permanent: the
address depends on where the site is hosted (`mikekestemont.github.io/bebibhist/#/record/…`), and nothing yet stops
a release from dropping or renumbering an id (contributions split from a volume, `-c5`, depend on the parser).
While so much still changes this is a goal, not a promise; the steps, from cheap to more involved:

1. **An id check per release:** `bhb release` compares the ids with the previous release and refuses, or lists, ids
   that disappear; an entry merged or withdrawn keeps a short page saying where it went. **Partly done 2 Nov:** an
   entry whose id changes keeps its former ids (`former_ids`, matched on file and element id against the previous
   build, `bhb/ids.py`), and the site opens an old link on the entry that had that id; the id that a different
   entry now holds goes to that entry. Matches and hand checks stored by id (`build/identifiers/`, the corrections,
   the language sample, the gold sheet) are rewritten to the new ids in the same build (`migrate_ids`), so a DOI, an
   ISBN or a correction stays with its entry.
2. **A permanent address** through w3id.org (free, community-run): `https://w3id.org/bhb/<id>` forwards to the
   record page wherever the site lives, so a move to another domain changes one redirect rule, not every link.
3. **A DOI per yearly release** through Zenodo (planned): the dataset is citable as a whole, and the w3id link
   cites the entry within it.

## 4e. Next: KBR's Belgian Bibliography for ISBNs and names (Mike, 2 Nov 2026)

The harvest of KBR's `BelgianDataset` (books and periodicals, oai_dc, `bhb identifiers kbr-harvest`) slowed down as it
went: KBR's server skips to the cursor, so a page took 6 s at the start and over a minute a third of the way in, which
put the end at two weeks off. On 3 Nov it was started again by date windows (`bhb/kbr_harvest.py`, each window at
most 10,000 records, so every page lies near the start of its list), on the server, for about a day; the pages of the
first harvest check it (every book in them must come back). Done on 3 Nov, in 12 hours: 211 windows, 11,571 pages, 1,065,469 records (KBR's list sizes say 1,134,837, about 2 % more in every window, all of whose pages came: records the server counts but does not give), 1,005,515 books; of the first harvest's 423,898 books, 13 are gone from the set. The full match (4 Nov): 12,427 books and volumes, 1,897 on the ISBN, 10,013 on an author, 517 on the publisher, 5,434 with an ISBN from KBR; a sample of 30 was right. 130 are left out for several editions with different ISBNs (volumes, reprints, translations); the matches of the partial harvest that are no longer there (86) are such books, where the full set holds another edition. Applied (4 Nov): a KBR link on 17,986 entries (11,559 books and volumes, 6,427 chapters through their volume), an ISBN from KBR on 7,161 (4,019 and 3,142), 449 matches dropped because the ermes year is another; given names written out on 10,289 persons, 1,192 on the matched books and 9,097 carried over; a sample of 25 was right. The full harvest holds back 719 names the partial one carried over (Balthazar, H.: KBR now has a namesake), as the rule asks. At 33 % of the first harvest the hit rate held at about
10 matches per 1,000 KBR books, in every stretch: about 10,000 matches expected. A test on the first 20 % (titles Z to "Ro", the server's order) matched 1,373 books and collected volumes
without an ISBN (same title plus the same author or publisher, years close), 540 of them with an ISBN; a sample of 25
was right. Extrapolated: about 7,500 matches and 3,000 ISBNs, and a KBR link for the rest. Built on 2 Nov (`bhb identifiers kbr`, `bhb/kbr.py`) and run on the partial harvest; it runs again when the harvest is done:

1. **Match** books and the volumes of chapters, as in the test; a match on the publisher alone also needs the same
   year. Add the ISBN and the KBR link (`uurl.kbr.be/bib/…`), machine-derived and labelled, like Open Library's.
2. **Fetch the `ermes` record** (one `GetRecord` per matched book, a few thousand requests, cached) for the year of
   publication, the publisher's full name and the authors' **KBR authority ids** (`Author_id_exact`).
3. **Full names on the matched book.** KBR writes names out with dates and an occupation ("Duquet, Frans (1922-2013)
   - heemkundige"). Where the entry has initials only and the initial agrees (loosely: OCR confuses I and J), store
   the full first name, the dates and the KBR id on the person; the printed form stays. In the test, 176 of 1,815
   persons on matched books; about 1,000 in all.
4. **Carry a name over to other entries** only when it is safe: the family name plus initial points to one person in
   the bibliography and KBR (one KBR id, one full name), the entry falls within the person's life (a death year rules
   out later entries) and nothing else contradicts it. "Prevenier, W." becomes Walter; "Janssens, J." stays as
   printed. The names found in the test occur with initials in 2,234 entries; the bibliography has 56,442 mentions
   with initials only, so this solves part of the problem.
5. **The site** shows the full name after the printed form, marked as machine-derived ("from KBR"), and the KBR id as
   a link, like the ORCID mark. A KBR id also groups a person's variant spellings for the author pages of the entity
   step.

Also in the records, for later: publishers' full names (for the publisher clean-up of §5c), the extent and language
as a check on ours, KBR's subjects as context for the LLM pass, and the periodicals' ISSNs and first issues.

## 4f. Next: faults found in a test session (2 Nov 2026)

A reader's test session on the live site (release `data-2026-11-01b`) reported eleven points. Checked on
`build/records.jsonl` of 2 Nov: six are faults in the data, three are search behaviour, two are known gaps.

**Done 2 Nov (release `data-2026-11-02`):** points 1, 2, 3, 4, 6 and 7, and the first hand correction (point 13,
`data/curated/corrections.csv`). Measured against the previous build: no entry under a "1789–19xx" heading is
"early-modern" any more (605 before); entries with a suggested period 36,058 → 14,336; "Alle" suggested 29 → 2 (one right, one a pun:
"(H)Alle(s)"); "Ibid." resolved 1,402 → 2,077 of 2,631; a name group right after "In:" now goes to the volume's editors,
which also stops 31 chapter authors from being read as editors (103 entries change). Still open: 8–12, 18, 19. **Done later on 2 Nov:** 5 and 17 (see there).

**A. Faults to fix by rule (before the meeting of 9 November where possible)**

1. **Period of the 1960–1972 headings.** A heading such as "Histoire sociale et économique, 1789–1969" gives no period:
   `_contemporary` needs "nos jours" or "contemporain" next to 1789. 3,068 entries under a "1789–19xx" heading lack
   the printed period; 766 have none, about 160 are "early-modern" (from the classifier code or a suggestion), e.g.
   `bhb:1969-14233`, `bhb:1964-7470`. Rule: 1789 followed by a year from 1950 on is the contemporary period.
2. **Suggested periods added to entries the print already places.** `facet_suggest` adds a second period even where
   the printed heading gives one: "L'époque des Habsbourgs" entries get "contemporary" (`bhb:1952-3281`,
   `bhb:1952-3529`), "avant 1790" too (`bhb:1952-2770`). The 90 % precision was measured on 2005–2008 and V-Smart
   2015–2017, not on old volumes. Suggest a period only where print and code give none, and measure on a held-out
   pre-1993 sample before showing it.
3. **Place names that are common words.** "Alle" (Alle-sur-Semois, `nis:91143B`) is suggested for 29 entries, one
   of them right ("Alle kerken van West-Vlaanderen"). Audit every suggested place whose name is also a frequent
   word in titles (Alle, Ham, As, Lens, …): keep it only with the full form ("Alle-sur-Semois", "Alle sur Semois")
   or in the printed place index. Redo the 100-entry sample on these names.
4. **"Ibid." left unresolved.** Of 2,631 entries printed with "Ibid.", 1,016 have no host: `resolve_ibid` only sees
   an "Ibid." that the parser put in the host title, not one left in the title or in parentheses
   (`bhb:1986-45356`, Rezsohazy: the host is the journal of `bhb:1986-45355`, *Nieuw Ts. voor Politiek*, 1986).
5. **Printed numbers repaired wrongly.** `bhb:1983-38992` is printed as n° 38984 (`label_raw`), but the label repair
   renumbered it, so "cf. n° 38984" in its contributions (`bhb:1983-40263`, Lebrun) points at another entry and the
   contributions get no year. 5,698 labels were repaired and 1,135 cross-references are unresolved. Audit the repair
   with the cross-references as evidence (a contribution citing n° X of a volume whose raw label is X), fix it, and
   then give contributions the year, place and editors of the volume they cite. A renumbered id must keep working
   (§4d, step 1).
   **Checked 2 Nov:** two faults, not one. (a) In 1983 the repair shifted a whole run of 417 labels by +8 (409) or +9
   (8), so the volume printed as n° 38984 became 38992 while 40 contributions cite "cf. n° 38984"; the raw labels look
   right. (b) A reference printed in round brackets, "(cf. n° 38984)", is not read as a cross-reference at all: 465
   such entries, almost all 1970–1989, are not linked to the volume they cite, so they get no year from it.
   **Fixed 2 Nov:** (a) the repair now keeps the longest run of labels that increase in printed order and repairs
   only the labels outside it, never against an earlier repair, and it reads letter suffixes (`38970a`) and `-c`,
   `bis.`: repairs fall from 5,698 to 160, and no run is shifted any more (there were such runs in 12 volumes);
   (b) "cf." and "voyez" are read like "Cfr.", in round brackets too, and a volume printed abbreviated without
   "In:" is linked when its words begin the cited volume's title; the linked volume lends its year. A cited entry
   whose people are all editors counts as a volume (the Arnould volume was tagged as a journal article), and an
   editor mark split from its full stop by a tag ("Duvosquel (J.-M.) ed</string-name>.") is now read: 346 entries
   get their editors.
6. **"coörd." and "coord." as editor.** "In: Devos (Greta) coörd." makes Devos an author of the chapter
   (`bhb:2001-33057`).
7. **The note "[host record not exported]"** is English on a Dutch or French page; translate it and link it to a
   short explanation on the About page.

**B. Search behaviour**

8. **Done 11 Nov 2026:** a name searched in all text lists what someone of that name wrote or edited first, when that is at least a quarter of the hits, with a link to the author search (`docs/DECISIONS.md`). **Names in all-text search.** A search for a name in "all text" also finds the chapters of volumes the person
   edited (Bisschop under Vanthemsche, `bhb:vs-1250412`) and hyphenated names ("Sieben" finds "Jansen-Sieben",
   `bhb:1999-28307`). The author field already excludes both. Rank entries where the name is an author first, and,
   when the words match an author, offer "only as author" next to the results.
9. **Subjects across languages.** "banques" does not find "Bankgeschiedenis" (`bhb:2001-33057`), which only appears
   among the related publications; "Hongarije" does not find "Hongrie". Two cheap steps: (a) a bilingual subject
   vocabulary from the printed headings, which pair French and Dutch ("Moyens de paiement, banques — Betalingsmiddelen,
   banken"), added at indexing as the place synonyms are (`data/curated/place_synonyms.csv`); (b) countries and
   foreign places with their names in four languages, the step already planned after the Belgian places. A title
   that names only a person (Mindszenty) is left to the related publications and the semantic search (S5).
   **Changed 2 Nov:** the same point came from a second reader ("gewoonterecht" does not find "droit coutumier", not
   even through the wand). The full answer is a machine translation of every title in the LLM pass (§5c, "Translated
   titles"); (a) is dropped. A separate "In other languages" block in the wand was considered and dropped
   (Mike, 2 Nov 2026): it would turn nothing into a little for "gewoonterecht" (2 relevant titles in 11) but stays noisy, and the
   wand recomputed on the translations should make it unnecessary.
10. (Note dropped, Mike, 6 Nov 2026: we should not start explaining everything.) **Matches through the printed heading.** "banken" finds entries under the heading "Betalingsmiddelen en banken"
    whose title does not name banks (`bhb:1964-7470`). This is intended, but the result should say why it matched
    ("found in the section heading"). Check also the 1964 heading tree: "d) Les villes" under "Moyens de payements
    et banques" looks misplaced.

**C. Display**

11. **Done 6 Nov 2026** (in the result line, "51 [1951]"). **Two-digit years (1952–1959).** 3,163 entries print the year as "52". The stored year is 1952 where the parser
    found it; show it in the list as "52 [1952]" (the bracket marks a supplied value, the printed text is untouched)
    and in the details row. About 12,500 printed entries still have no year at all (1950s: 10 %, 2000s: 15 %), mostly
    contributions whose volume is a cross-reference (point 5).
12. **Italics** mark what the parser read as the journal or book title, so they vary where the reading fails:
    "*Courrier hebdomadaire du* CRISP" (`bhb:1989-52364`, the journal cut at "du"), "*Banques et entreprises*" typed
    as a book while it is a chapter of *La Wallonie, le Pays et les hommes* (`bhb:1976-27919`). Fix these two
    patterns by rule (a journal title does not end on a preposition; "Title. Book, II, place, year, pp." is a
    chapter); the rest goes to the LLM pass (§5c). **Done 6 Nov 2026:** a journal title cut after a preposition is
    finished from the print (30 articles, the *Courrier hebdomadaire du CRISP* among them); the chapter was fixed by
    the LLM pass.
13. **OCR in names** ("Zuznkir" for Zumkir, `bhb:1952-3797`). Propose a correction, flagged, where a name occurs
    once, is one or two edits from a frequent name with the same initial, and the KBR authorities (§4e) or the LLM
    pass agree. **Done 6 Nov 2026:** `bhb corrections names` (`bhb/name_ocr.py`), 236 names in
    `data/curated/ocr_names.csv`, with KBR's authors as the check; the printed citation stays.
14. ~~A "report an error" link~~ Dropped (Mike, 2 Nov 2026): a mailto link would be simple, but nobody is
    available to read and check the reports. Corrections go to `data/curated/corrections.csv` by hand.

**D. Not by code**

15. The 537 host records missing from the V-Smart export (§9 of the internal plan, point 7): asked of the State Archives (Mike, 2 Nov 2026).
16. Collected volumes printed with their contents still read as one entry (`Vader Hoste`, 1989; the Mennekens volume,
    1995): §5c.

**E. From a second test session (2 Nov 2026)**

17. **Done 2 Nov:** `data/curated/journal_successions.csv` names a journal renamed under one ISSN and the year of
    the new name; spellings whose articles predate it go to the predecessor, under its own name (here 10 spellings,
    45 articles). A rule on years alone was tried and dropped: a journal's anchoring spellings often cover only the
    recent years, so it split off 58 written-out variants of the same journals. Other renamed journals are added as
    they are found. **Predecessor journals merged into their successor.** "Bijdr. Gesch. Ned." (`bhb:1956-8208`) is grouped under
    BMGN by its ISSN (`issn:0165-0505`, rule "abbreviation" in `data/curated/journal_spellings.csv`), but the
    *Bijdragen voor de geschiedenis der Nederlanden* (1946–1969) only became the *Bijdragen en mededelingen betreffende
    de geschiedenis der Nederlanden* in 1970. A spelling may join a journal by abbreviation only when its articles fall
    within that journal's years; otherwise it stays a journal of its own, linked to its successor. Check the other
    ISSN-anchored journals for the same merge (a title change or a fusion), and give the predecessor its own ISSN
    where it has one.
18. (Dropped, Mike, 5 Nov 2026: too much hand work for what it gives.) **Variant names of persons in titles** ("Godelieve" / "Godeliph" of Gistel): a list of name variants, added at
    indexing as the place synonyms are, starting with saints and rulers; Wikidata gives many of the variants.
19. **Done** (confirmed by Mike, 11 Nov 2026: the map has a layer of historical territories and one of dioceses).
    **Historical territories on the map**: their borders changed over time; start with the dioceses, whose borders
    were steadier, after the foreign places.

Order: 1, 2, 3, 4, 6, 7 first (rules, a day or two, then a release); then 8 and 11; then 5, 9, 10, 12, 13; 14 after
the meeting decides the address. Every fix gets a test on the record ids above.

## 4g. To do: a trailer for the site (Mike, 8 Nov 2026)

A short motion-graphics trailer (about a minute) that shows what the bibliography is and makes historians want to
use it: an HTML page animated with GSAP, rendered frame by frame to MP4 with ffmpeg, with music. Leave each text on
screen long enough to read (a pause of 0.5–1.5 s after every text moment), and check the sound by ear, not only the
frames. What to show: the
printed volumes since 1952 turned into one searchable list, a search typed and its results, the map of subjects,
the places, and an entry with its DOI or KBR link. Build it once the site is stable (after the
fixes of §4f and the new State Archives export), from real screens of the site; the source goes in the repository,
the video beside the site, not in git.

## 4h. Done: translations copied from a neighbouring title (Mike, 9 Nov 2026; built 9 Nov, in the data since `data-2026-11-10`)

**Done.** Steps 1–4 below are in the code (`bhb citations` checks every title translation and translates a flagged
one again for its title alone, also as part of the pass; commits 03cd21e, 012d9cc) and in the data. One change to
step 2: a translation made again is kept even when the check still objects, since about half the objections were
about style. The search checks (`site/tests/search-checks.mjs`) check that a search for "Deploige" no longer
lists the 1979 Vatican articles (`bhb:1979-33187` to `-33190`). The three changes listed at the end of this section are in the data too: no entry has Latin as its
language, and no entry without a year has a linked volume that has one (checked on the build of 10 Nov 2026).

A search for "Deploige" (within results, newest first) lists entries that do not mention him, "found via a machine
translation". The model translates titles 25 to a request (`ask_titles`), and within a request it sometimes gives an
entry the translation of a neighbour: in 1979, `bhb:1979-33187` to `-33190` (Aubert, Plavsic, Papeleux, all on the
Vatican) have as Dutch "translation" the title of `bhb:1979-33186`, "Mgr. Simon Deploige aan het Vaticaan (dec.
1914–juli 1915)"; their English translations are right. The ids in the answer match, so the id check of
`ask_titles` does not catch it. Another case: the 1980 entry by Maes on Conscience's «Leeuw» has as French
"translation" the title of another poem ("Le «Psaume» de Conscience…"); one translation also changed a printed 1793
into 1709.

Measured on the release of 7 Nov: a year in a translation that is not in the printed entry flags 355 entries, most of
them rightly translated (an OCR fix "I960" → 1960, "jaren vijftig" → 1950s), some copied. Errors without a year are
not found this way: the number is unknown, probably a few hundred of 183,501 translated titles. Translations are for
search only (the printed text stays), but each wrong one makes false hits.

Every answer is cached, so the next pass (the new State Archives export) gives the printed volumes the same
translations again: fix this first.

1. **Check every translation, locally.** bge-m3 (the model of the map of subjects, `build/vectors/`) gives the
   similarity across languages of each title and each of its translations; a low one, or a year not in the printed
   entry, flags the translation. Look at the distribution and a sample before choosing the threshold.
2. **Translate the flagged titles again, one title per request** (OpenRouter, cached, a few euros at most); keep a new
   translation only when it passes the check, else leave that language empty.
3. **Build the check into the translation step** (`ask_titles` and the run in `cli.py`), so a pass catches it by
   itself; consider smaller requests.
4. A new data release (`bhb citations apply` onward, `npm --prefix site run verify`) and a deploy; add a search check
   that "Deploige" no longer finds `bhb:1979-33190`.

Also in that release (decided 9 Nov 2026, in the code, not yet in the data): a title read as Latin gets no language
(`NOT_ASSIGNED` in `bhb/language.py`); an article with such a title takes its journal's language. About 260 entries
lose "Latin", half of them Dutch or French titles with a Latin name or quotation.

Found in a round of searches (9 Nov 2026), for the next release: 1,263 entries without a year whose linked volume
(`host.id`, "(cf. n° …)") has one; the pipeline takes a volume's year only from the entry's own host fields
(`year-from-host`). Take it from the linked volume as well, marked the same way. Done in the code (`borrow_host_years`), as are the
volume editors' ORCIDs (Vanderputten) and ORCIDs before 2000 within 30 years of a person's first iD; all three reach
the data with the next release.

## 4i. Candidates from VABB-SHW for the years still to be collected (decided 9 Nov 2026, aimed at 2024 on 25 Nov 2026)

The volumes 2018–2021 are in the data since 24 Nov 2026, and 2022 and 2023 are expected as manuscripts, so the first
year still to be collected is 2024. `bhb candidates vabb` proposes the publications of the Flemish Academic
Bibliography (VABB-SHW, CC BY 4.0) that the bibliography would include. The list is internal: it goes to an inbox in
the Commission's Zotero library once that is set up, where an editor reviews it (Mike, 11 Nov 2026). It is not shown on
the site and not put in a data release.

- **Data.** Edition 16 (2015–2024) was published on Zenodo on 30 Nov 2026 (10.5281/zenodo.24680339) and is read from
  `build/external/vabb-16` since 6 Dec 2026: 8,925 publications of 2024; 2023 grew from 8,148 in edition 15 to 9,752, 2022
  from 10,006 to 10,495. Same files and columns as edition 15, plus `mergecolumn` (unused) in the standard numbers.
  With it `bhb identifiers vabb` accepts 8,416 matches (8,357 with edition 15): 66 gained, 55 of them of 2020–2021, 7
  lost and 66 moved to another VABB record (records VABB revised or merged); compare before a release.
- **Model** (`bhb/vabb_candidates.py`): the logistic regression of 1 and 11 Nov, unchanged. It is measured on 2018–2021,
  the four most recent complete volumes, trained on 2000–2017 (before: on 2006–2008), then trained on 2000–2021.
- **Measured** (42,593 VABB publications of 2018–2021, 2,018 matched to an entry): average precision 0.50. From 0.5 it
  proposes 720 a year, 338 of them matched to an entry (precision 0.47, recall 0.67); from 0.8, 437 and 248 (0.57, 0.49).
  A looser comparison (the same DOI, or a title at 85 with an author in common) finds another 42 a year in the volumes.
  By year, 505, 372, 335 and 304 of the proposals are in the volume: 5.5 % to 3.4 % of it.
- **Read by Claude** (not by an editor), on title, author and journal against the editor's published criteria: of 50
  proposals from 0.8 that are in no volume, 18 are in scope, 8 doubtful, 24 out of scope; of 50 from 0.5 to 0.8, 5, 12
  and 33. The 23 in scope were searched for by author and title words in every volume from 2016 on: none is there. So of
  what is proposed about 77 % is right in group A (from 0.8) and 42 % in group B (0.5 to 0.8); on 2021 alone 73 % and
  34 %. The 85–90 % of 11 Nov, from 40 candidates, was too high.
- **Later additions** explain little of the fall: of the matched publications of 2018, 2019 and 2020, 6, 2 and 2 % stand
  in the volume after their year. The measure knows the volumes up to the year before; for 2024 the newest in hand is
  2021 until 2022 and 2023 arrive.
- **Languages.** No language is left out; Dutch, English, French and German are favoured (Mike, 25 Nov 2026): they decide
  which source is added next, and do not change a score. They are 98 % of the entries of 2019–2021 whose language is known.
- **Coverage** of the entries of 2019–2021, by our matches (lower bounds of what the sources hold):

  | | All | Dutch | French | English | German |
  |---|---:|---:|---:|---:|---:|
  | Share of the entries | 100 % | 45.9 % | 29.6 % | 14.5 % | 2.3 % |
  | VABB | 5.5 % | 3.4 % | 1.5 % | 22.1 % | 1.3 % |
  | Crossref, articles in journals of our list with an ISSN | 6.8 % | 3.7 % | 7.8 % | 16.6 % | 1.4 % |
  | KBR (books only: a chapter's KBR link is its volume's) | 7.2 % | 7.6 % | 8.4 % | 3.6 % | 1.4 % |
  | Any of these | 17.5 % | 13.6 % | 17.4 % | 33.1 % | 3.9 % |
  | Chapters with a Crossref DOI, no ready way to list them | 6.2 % | 0.7 % | 4.8 % | 26.0 % | 14.5 % |

- **Other sources, tried on 25 Nov.** K10plus (SRU, no key) asked for 2021 and twenty Belgian subjects (`pica.sw`, `pica.jah`) lists
  835 records, 208 of which match entries of the 2021 volume; 70 of the 140 entries found are in none of the three (22 French, 19
  English, 18 German, 11 Dutch, nearly all books: 17 of the volume's 56 German books, 37 of 254 English ones). Looked up by
  title, 30 a language from what the three lack: K10plus 13 of 30 German, 8 of 27 English, 1 of 30 French, 1 of 30 Dutch; Sudoc
  6 of 26, 5 of 30, 0 and 0; OpenAlex (15 a language) 4, 5, 1 and 0. Of 60 French entries at random DIAL has 1 (95 % interval to 9 %)
  and ORBi none (its lookup missed 2 of 5 controls). Isidore failed all 32 controls, so its result says nothing; UniCat's
  SRU refuses (403); DNB was not tested properly. OpenAlex needs a key beyond a small daily allowance.
- **Recurring journals.** 60 % of the Dutch articles of 2018–2021 are in 144 journals found in at least three of the four
  volumes, 93 % of them without a DOI; 48 % of the French ones in 95 journals, 77 % without.
- **A newest year is incomplete.** Of the publications of 2017 the bibliography lists, edition IX, whose newest year was 2017,
  had 445 of the 544 in edition 15 (82 %). The 2023 list grew from 499 (edition 15) to 656 (edition 16).
- **Output** (6 Dec 2026, edition 16; same measure, average precision 0.50). `build/candidates/vabb-<year>.csv`, `.jsonl`
  and `.ris`, and `vabb-report.md`: 662 for 2022, 656 for 2023 and **571 for 2024** (326 in A, 245 in B), of which 57
  articles are left out because Crossref's 2024 list has their DOI (43 in A), so 514 remain (115 Dutch, 366 English, 26
  French, 1 German, 6 other). By the shares of 2018–2021 the 571 hold about 295 titles a volume would list and 58 in
  scope outside it (at 2021's rate 251 and 68). The lists of 25 Nov are in `build/candidates/superseded-2026-11-25`.
  The report counts them by language. Each row has its group, the reasons known to the bibliography (an author's family name, the journal, the series), and
  what VABB gives; the RIS file imports into Zotero with the source and group as tags. VABB has no volume or issue
  number and no place. The lists of 11 Nov (2018–2023) are in `build/candidates/superseded-2026-11-11`.

Next: (a) done 6 Dec 2026, the run for 2024 on edition 16; (b) when the manuscripts of 2022 and 2023 arrive, `bhb identifiers
vabb` leaves out what they contain, and the rest goes to the editor as possible additions; (c) reading accepted titles
back from Zotero (`MAINTENANCE_PLAN.md` §5); (d) the same inbox for, by readiness, Crossref articles by the ISSN of our journals (§4j, done
for 2024), KBR (§4k, done for 2024), a checklist of the
recurring journals for Dutch and French, K10plus, and the francophone repositories for balance (OAI-PMH: ORBi
`orbi.uliege.be/oai/request`, DIAL `research.dial.uclouvain.be/server/oai/request`; DI-fusion's is not found yet); (e) a shortlist of subject codes: a linear model trained on 2009–2020 has the right
code first for 40 % and among its first five for 67 % of the 470 entries of 2021 that are in VABB.

## 4j. Candidates from Crossref for 2024 (25 Nov 2026)

`bhb candidates crossref --year 2024` (`bhb/crossref_candidates.py`): the articles of a year in the journals from which the
volumes since 2015 took articles, scored by the model of §4i trained on the same journals' articles of 2018–2021. Internal,
like VABB's list: for review in the same inbox, not on the site, not in a release.

- **Harvest.** 1,159 journals with an ISSN; 13 with more than 500 articles a year are left out (23,000 articles of 2024, nine
  of the bibliography's in four years). 53,740 articles of 2024 and 55,000–57,000 a year for 2018–2021, in some 790 requests,
  one at a time, about 45 minutes; each request stands on its own (an answer that does not hold every article is asked again
  in halves) and is cached in `build/cache/crossref-journals`. An article's year is the printed one: of the 2020–2021 volumes'
  articles it is the entry's year for 95 %, Crossref's first date for 91 %, so those online earlier are asked for too.
- **Measured** on two held-out years, a journal counting from the volume after its first article. The harvest of 2021 reaches
  445 of the volume's 8,982 entries (5.0 %; matched by DOI, or on title, author and year). Average precision 0.47 on 2021.
  Tried and not better: word beginnings, a journal's share taken, other class weights.
- **The list for 2024**: 660 from a score of 0.7 (395 in group A from 0.9, 265 in B), an article with two DOIs once: 267 French, 183
  English, 182 Dutch, 3 German, 25 other or unclear (Lingua on the title: `language_suggested`, for the counts only). By rank,
  the best 395 and the next 265 of 2020 (trained on 2018–2019) held 248 and 94 of the volume, of 2021 (on 2018–2020) 215 and 84.
- **Read by Claude** (81 of the list): in A 38 % clearly in scope, 40 % doubtful, 22 % not; in B 22, 24 and 54 %. The doubtful
  ones are mostly present-day politics and society in La Revue Nouvelle (the volumes took 56 of 126 articles in 2020, 19 of 119
  in 2021) and the Courrier hebdomadaire du CRISP (39 of 50 in 2020–2021).
- **With VABB.** The lists hardly overlap: for 2021 VABB's 273 and Crossref's 281 entries make 509 (5.7 % of the volume), 45 in
  both: 222 Dutch, 149 English, 122 French. Done 6 Dec 2026: VABB's 2024 list leaves out the 57 articles whose DOI is on this one.
- **Book reviews** are in a list of their own, `crossref-2024-reviews.*` (72 by the same score; WT 20, BMGN 18, TSEG 11). The
  volumes list none: of 17,495 reviews of 2018–2021 in these journals one is in them (a survey of periodicals), and of 242,000
  entries since 1952 fifteen begin like a review; now and then the older ones note a review with the book (bhb:1960-1792).
  Whether to list them is a question for the editor and the Commission (Mike, 25 Nov 2026).

## 4k. Candidates from KBR's Belgian Bibliography for 2024 (25 Nov 2026)

`bhb candidates kbr --year 2024` (`bhb/kbr_candidates.py`): the books of the legal deposit in the harvest of 3 Nov, scored by the
model of §4i with the publisher, its place, KBR's subjects and the kind of shelf mark, trained on the deposits of 2018–2021.
Internal, like the other lists.

- **The year.** KBR's copy (Dublin Core) has the year of deposit only. Of the books of the volumes 2018–2021 41 % were deposited in
  the volume's year, 45 % the year after, 10 % and 4 % in the next two. So the list for 2024 is drawn from the deposits of
  2024–2026, and the year of publication is read from KBR's fuller (`ermes`) records: from the cache, and with `--fetch` from
  KBR, one a second (2,054 fetched on 25 Nov). A book of another year is left out; one whose year is not known yet stays, without a year.
- **Listed.** `kbr.csv` (the entry's book, or the volume of a listed chapter) misses books whose titles differ in a letter or a
  subtitle; a looser comparison with an author, editor or publisher in common finds 532 more among the deposits of 2016–2024.
  The bibliography knows an author only from volumes three years before the deposit, so a book does not see its own entry.
- **Measured** by deposit year, a book KBR describes twice counted once: of 2021 (trained on 2018–2020, 788 of 17,468 listed) 348
  from 0.9 with 191 listed (55 %), and 499 from 0.7 to 0.9 with 178 (36 %); of 2020 (on 2018–2019, 626 of 11,175) 191 with 134
  (70 %) and 290 with 126 (43 %). From 0.5 to 0.7: 21 % and 32 %.
- **The list for 2024**: 605 (239 from 0.9, group A, and 366 from 0.7, group B): 339 Dutch, 205 French, 42 English, 5 German, 14 another
  language or none (of a book in several the first counts). The other 1,545 of the 2,150 deposited 2024–2026 with such a score are of other
  years: 28 % are of 2024, not the 40 % (about 860) that a sample of 100 gave before the years were read. Publisher
  605, author or editor 531, ISBN 445. At the rates measured a volume would list 260 to 330 of them. The copy stops at 3 Nov 2026, so
  a later harvest adds some (one book in seven of a volume is deposited two or three years after it). Two records of one book whose
  titles differ, or a work and its parts, are still listed apart.
- **Read by Claude** (118 of the 605, two random samples): in A 40 clearly in scope, 9 doubtful, 4 not, of 53; in B 35, 12 and 18 of
  65. More than the volumes took: the reading may be more generous than the editor's, or the volumes lack books.
- **With VABB and Crossref.** For 2021 KBR's list holds 290 entries, VABB's 273, Crossref's 281, together 792 (8.8 % of the volume: 344
  Dutch, 242 French, 168 English, 6 German); 7 in KBR's and VABB's, none in KBR's and Crossref's. KBR's also holds collected volumes with
  292 listed chapters, which it does not describe.

## 5. Order, effort and stop points

| Step | Effort | Stop point |
|---|---|---|
| A1–A5 deployable site | ≈1 day | Mike enables Pages |
| B1–B7 heading tree | 1–2 days | **report the B6 table to Mike** |
| C1–C2 scheme and theme map | 1 day | Mike / the editor review `theme_map.csv` |
| C3–C9 crosswalk draft, classifier, thresholds, report | 3–4 days | **report C8 to Mike**; crosswalk goes to the editor |
| D1–D3 site | 1–2 days | deploy |
| E1–E2 fonts and sizes | ½ day | **do these first**, right after the step in progress |
| E3–E11 search and result list | 3–4 days | after D, or while waiting at a stop point; report index size and first-search payload |
| Human review of `heading_crosswalk.csv` | 2–4 days (the editor) | rebuild; nothing in code changes |

Commit per step, with tests. Record every decision you take yourself in `docs/DECISIONS.md` (one line, with the
reason). Keep `printed` untouched. Update the internal project plan §9 at the end.

---

## 5b. Done: language of publication (added 31 Oct 2026, built 2 Nov 2026)

Built 2 Nov (`bhb language apply`, `bhb/language.py`): 92 % of the entries have a suggested language, read from the
title by Lingua, or for a title of names only from its journal or volume; 1,306 titles printed in two or more
languages have each; the editors' bracketed translations never count. Checked on 40 entries per decade: 98.8 %
exactly right (`data/curated/language/`). The site has the facet and shows the language as suggested. Still open:
the LLM pass's language as a check where both exist, and the language in the exports (RIS `LA`, MODS).

No entry had a language (0 of 183,578). It would serve in several places:
- **a facet** "Language / Taal / Langue", multi-valued (a bilingual title has two), beside period, subject and place;
- **matching**: a translated edition is another publication with its own ISBN (the Dutch and English *Hieronymus
  Cock* catalogues); `bhb.identifiers` now refuses a match when the function words of the two titles disagree, which
  a real language value would do better;
- **similar publications and search**: measure and steer cross-language neighbours; choose the stemming per language;
- **the citation clean-up pass**, whose schema already asks the model for the title's language, as a check.

Method: a local, open language identifier on title and subtitle (no API), checked against the model's answer and a
hand sample per period; V-Smart may carry a language code in the raw export, to be checked first. Values are machine
values and shown as suggested; a title in two languages gets both.

## 5c. The citation clean-up pass: collected volumes printed with their contents (Mike, 1 Nov 2026)

**When (Mike, 2 Nov 2026):** the full pass, translations included, waits until after the meeting of 9 November,
where it is decided together, since it is relatively costly.

**Pilot (3 Nov 2026, `bhb citations pilot`, reports in `build/citations/`).** 217 batches in printed order (1,925
entries, 328 on an answer key: 288 DOI matches and the 40 corrected intern rows of 1992), balanced by decade.
Mistral Small 4 (`mistralai/mistral-small-2603`, open weights, through Mistral's EU endpoint), without reasoning,
prompt v3 (a hint for the editors' bracketed translation, two worked examples) and one rule after it (`tidy`: a
bracketed translation put in the subtitle goes to `title_translated`): with the parser's value where the model gives
none, 83.3 % of the DOI-fixed fields right against 82.3 % for the parser alone (title 92.0 against 93.4 %, volume,
issue and first page at or above the parser), 99.8 % of the entries answered, translations complete (0.01 missing
per entry), 98.4 % of its copied values found in the printed text, $0.21 per 1,000 entries. Left out: Ministral
14B (a third of its batches come back with wrong ids), Mistral Large 4 (it always reasons, about 75 times the cost),
Qwen 3.6 35B (a third of its batches run into the token cap); DeepSeek V4.1 Flash (non-EU) is not better.
Reasoning ("low") gains only on titles, at three times the cost and with three times the missing translations; the
vendor's JATS mark-up instead of the plain text helps titles but makes the model invent more values (13.6 % of the
entries hold a value not in the printed text, against 9.2 %). The model's written-out journal names (`title_full`)
are too few and too loose to group journals by (15 % of articles, half of them the curated name); the rules keep
that task. Both answer keys come from entries the parser already gets nearly right (a DOI or a gold row is accepted
on a matching title), so the pilot shows that the model does not make these worse, not what it adds on the hard
entries: that needs a hand-checked random sample (about 150 printed entries, by decade and type), which comes next,
and a check of its OCR fixes against the second digitisation of 1960–63 and 1966–69 (Persée).

**Hand-checked key (3 Nov 2026, `bhb citations key`, `data/curated/citations/key.csv`).** 150 printed entries at
random, 25 per decade, every field checked against the printed text (by an AI assistant; no person has reviewed it
yet), split into a tuning half (`dev`) and a test half (`test`) used once. Unlike the DOI key it shows where the
parser fails: on the test half the parser gets 86.9 % of the fields right, but type 84 %, place 45 %, publisher
50 %, extent 56 %, series 50 % (books read as articles, their imprint as a host). Prompt v4 (parsing only: rules for
the publication type, the 1950s two-digit years, the volume's editors, glosses in brackets; five worked examples;
translations in requests of their own; collected volumes with the full schema) and rules after it (`tidy`) get
96.7 % on the test half against 94.2 % for v3 (type 100 %, publisher 100 %, extent 95 %, series 100 %), with the
parser's year where the model gives none; every other field taken from the parser makes it worse, since the
parser's errors come back. Giving the model the parser's draft to check ties with v4 (96.4 %) and makes it invent
slightly more; batches of 5 or single entries are no better than batches of 10 on the tuning half (95.1, 95.2
against 94.6 %), and single entries cost more. Fixes by rule after the model: a bracketed translation put in the
subtitle; a bracketed gloss after the host; a two-digit year taken for the issue; no publishers for an article. OCR
fixes are kept only when one printed word changes by one or two letters (about two thirds pass); checking them
against the Persée digitisation is still to do. About 5 % of the entries still hold a value that is not in the
printed text.

**OCR fixes against a second digitisation (3 Nov 2026, `bhb citations ocr`, `bhb/ocr_compare.py`).** The Persée
PDF of 1960–69 is converted per year (`build/persee/`) and paired with STRAIVE by print number: 9,618 entries,
234,020 words. After typography is set aside (’ and ', the superscript ᵉ, hyphens, Greek look-alike letters),
4,697 words are read differently. Neither reading is taken as the truth: the word that occurs elsewhere in the
bibliography wins, which decides 409 for Persée (an OCR error in STRAIVE: "Toumai", "Alired", "Gezette") and 1,959
for STRAIVE (Persée splits and garbles more), and leaves 2,329 undecided (rare names, short words). The page images
show that agreement is not proof either: both OCRs read "iite" for a broken "site", and the print itself has
"calde" for "valde". On 1,095 entries of these years, prompt v4 proposed 82 OCR fixes: 20 confirmed by Persée, 28
where Persée reads as STRAIVE, 34 unresolved; it found 18 of the 55 errors the comparison decides in those entries.
Many of its fixes are no OCR errors at all (historical spellings modernised, "Eksamen" → "Examen", "Gent" → "Gand",
punctuation), so a fix is kept only when one printed word, rare elsewhere in the bibliography (fewer than 3
times), becomes one that occurs 3 times or more: 20 of the 82 remain, of which about five in six are right (12
confirmed, 3 of the unresolved and 2 of the "contradicted" right on the page image). The model's OCR fixes are
therefore proposals for review, not corrections; the 409 decided by the comparison can be applied by rule to
1960–63 and 1966–69 as `ocr` corrections, marked as machine-derived.
Applied 3 Nov 2026 (`bhb corrections persee`, `data/curated/ocr_persee.csv`): of the differences the word counts
decide for Persée, a correction is left out when Persée splits a word STRAIVE prints whole, for a short word before
a full stop (an abbreviation, "arr."), for a word with œ or æ (an old spelling the print has), and for a given name
that does not occur as a given name elsewhere ("Mueller (Harmut)" is no "Hannut"); 371 remain, written in STRAIVE's
typography, and 368 apply (whole words only). A sample of 24 checked on the page images before these rules had 21
right. The entries are flagged `corrected-ocr-machine`.

Some printed entries hold a whole collected volume with its contents in one paragraph, sometimes twice, for a Dutch
and a French edition (`bhb:1997-19050`, "Nieuw licht op Leopold I & Leopold II. Het archief Goffinet … Nouveaux regards
sur Léopold Ier & Léopold II …", 1997). The rules (`split_contents`) split only part of them: in that entry three
contributions are found, the second edition is not seen, and every contributor ends up among the volume's editors.
About 440 entries print three page ranges or more in more than 500 characters, mostly in 1980–2007; 81 of them list
eight persons or more.

The LLM pass should parse such an entry into **one host entry per edition** (editors, title, place, publisher, year,
extent) and **one contribution entry per item** (authors, title, pages), each contribution tied to its host and the
two editions tied to each other as translations. The schema needs a `contents` list and an `editions` list for this;
the printed paragraph stays the citation of the host entry, and each contribution keeps its slice of it, as the rule-
based split already does. These entries go to the pass whatever their DOI status, since a matched DOI says nothing
about their contents.

**Series (Mike, 1 Nov 2026).** The pass should also return a book's series title and number apart (most are
already split: 11,149 entries have a series, 8,181 with a separate number; about 265 still hold a number in the
title), so the series row is a link to every entry in the series (done on the site through a series field in
search). Abbreviated series names ("Elseviers histor. biblioth.") should be grouped under their full name, first by
the rules that group journal spellings (`bhb/journals.py`: a full name, variants, abbreviations that fit one full
name), then by the pass for what the rules leave. Until then the series link searches the words of the series' name in a
series field (since 1 Nov), so "Elseviers histor. biblioth." and "Elseviers historische bibliotheek" are separate;
once series are grouped, the link opens the series by its id, as the journal link does, with every spelling under
one name. The same entry (`De Lage Landen van Prehistorie tot 1500`, 1978)
shows another error the pass must correct: the place and publisher ("Sint-Stevens-Woluwe, Elsevier") read as a host,
so a book is typed "other".

**Rules and the pass together (Mike, 1 Nov 2026).** The pass reads every field of the entries it is sent, not only
the problems listed here, and every field where it disagrees with the parser is a proposed correction (the extent
"xv–293 p.", stored as "293 p.", is one). A fault with a fixed pattern is still also fixed by rule: that is certain
and free, reaches the entries the pass is not sent (those with a DOI or VABB match), and leaves fewer differences to
sift, so the real disagreements stand out. Rules where the pattern is fixed, the model where reading is needed
(Ibid., abbreviations, publishers, odd entries), and their comparison as the check.

**Context: batches in printed order, not single entries (Mike, 1 Nov 2026).** Many printed entries only make sense
with their neighbours: "Ibid." and "Id." point to the journal or author of the entry before, "In: id." to the same
person, a volume's contributions follow the volume, cross-references point to other numbers, and the section heading
says what the entry is about. So the pass sends about ten consecutive entries of one section a request, each with
its id, together with the entry before them (as context, not to be parsed) and the section heading, and asks for one
answer per id. Every answer is checked: the same ids, as many, in the same order; a batch that skips or merges an
entry is asked again entry by entry, with its neighbours as context. What the rules already resolve goes along as a
hint (the journal behind an "Ibid.", 1,411 entries; split volumes; cross-references), so the model decides only where
the rules stop. A collected volume printed with its contents is one batch on its own. Batches also cost less: the
instructions and schema (about 1,000 tokens) are sent once per ten entries. The pilot compares batches of ten with
single entries on the same answer key, per field and in cost.

**Publishers (Mike, 1 Nov 2026).** Publishers are printed abbreviated and in many spellings ("Oxford Univ. Press",
"Oxford University Press", with or without a place). As for journals and series, the spellings are first grouped by
rule: abbreviations written out ("Univ." → University), and, from 1970 on, the publisher code inside the ISBN (0-19- is
Oxford University Press), which does not depend on the spelling. The groups are then tied to Wikidata, where most
publishers have an item (often with ISNI and VIAF), and to KBR's authority ids (publishers appear there as
"Éditeur" with an id); the Library of Congress name authority covers large foreign publishers. There is no single
authoritative list. The pass handles only what the rules leave, and the printed spelling stays in the citation.
The same entry (`Anstey, King Leopold's legacy`, 1966) shows a parser fault to fix by rule: the extent printed
"xv–293 p." is stored as "293 p.", so the roman-numbered preliminary pages are lost.

**Themes and periods (Mike, 1 Nov 2026).** The same pass can propose the subject area (theme) and period where they
are still missing or only suggested by the local classifier: before 1993 a theme is on 14–36 % of the entries, and
the pre-1993 headings are not yet tied to the scheme. The model is given the title, subtitle, journal or volume, the
printed section heading and, where one is known, the abstract; it has not read the publications, so it is not asked
to remember them. Abstracts come through the DOI (Crossref, and OpenAlex's abstract index), for about 10,000 entries,
so mostly the recent ones; following `docs/DECISIONS.md` they are used for classification and search, and shown only
where the publisher has opened them (I4OA). Its proposals stay marked as machine-derived, like the classifier's, and
are checked against the gold sample before they are shown. Odd narrower labels (such as "› l education the
sciences") are fixed in the scheme, not by the pass.

**Language (Mike, 2 Nov 2026).** The local language step (§5b) stays: it covers the entries the pass is not sent
(a DOI or VABB match, or already right) and is needed before the pass, as a guard in DOI/VABB matching. No more work
goes into it; the pass checks it. The schema's `language` (`bhb/citations.py`, one ISO 639-1 code) becomes a list, so
a title printed in two languages gets both, and its description says that the editors' bracketed translation of a
title is not a language of publication, the rule the local step follows. The local value goes along as a hint, like
the journal behind an "Ibid."; where the model and the local step disagree, the entry goes on a review list.

**Translated titles, for search across languages (Mike, 2 Nov 2026).** A reader looking for "gewoonterecht" should
also find "droit coutumier", and the wand does not get there: only 23 % of a Dutch or French title's similar
publications are in the other language (about 40 % if language played no part), and subtracting each language's mean
vector raises that only to 32 %. Embedding the query itself does not either: for "gewoonterecht" the 15 closest titles
are 13 Dutch and 2 French, and bge-m3 (2.2 GB) cannot run in a reader's browser anyway. So the pass translates every
title (title and subtitle) into **Dutch, French and English**, the languages it is not already in: English serves a
reader who searches in English, and Dutch and French connect the two languages of the bibliography both ways. Every
title is translated, so entries the pass is not otherwise sent (a DOI or VABB match, or already right) go in separate
requests with the title only, about 180,000 titles and some 10 million output tokens in all. The translations are
indexed for search only, not shown (Mike, 3 Nov 2026); a hit found only through one says so. Names of persons and
places stay as printed (Luik/Liège excepted), and the editors' bracketed translation, where there is one, goes along
as a reference. Since nobody reads them, the hand check of 50 titles per language pair is dropped; a read of the
210-title sample (with historical terms) found them good, the glossary in the prompt fixed the term errors it showed
(*leenhof* as *échevinage*), and a few slips (a place name changed) do little harm to search. Still to measure:
the index growth against the 224 MB now (translations roughly double the indexed title words). The Dutch–French term list of §4f point 9 is
then not needed for search; built from the 18,038 printed title pairs, it would only serve as a check on the
translations. The similar publications (the wand) are then recomputed on the English translations as
well, so that every title is compared in one language; the share of neighbours in another language is measured before
and after. That should make a separate "other languages" block in the wand unnecessary, so none is built now.

**The full pass (4 Nov 2026).** Mistral Small 4 (`mistral-small-2603`, prompt v4), on Mistral's EU endpoint: 129,032
of 129,220 entries parsed in 17,169 batches ($20.29), 183,501 titles translated ($14.23), $34.52 in all; 188 entries
unanswered keep the parser's fields. On the 145 entries of the hand-checked key it answered, 97.1 % of the fields are
right against 84.5 % for the parser, and in all 37 entries where the two give another type the model's is right.
`bhb citations apply` (after `bhb build`) writes the fields in place of the parser's, flagged `parsed-llm`, with the
model and prompt in `provenance.parser`. Kept from the parser: the persons where the model gives none (642 entries),
the year where it gives none, the link from a chapter to its volume's record with the volume's editors, a host found
through a cross-reference, and the roles the schema lacks (compiler, preface); a collected volume's authors are not
its chapters' authors, a chapter split from a volume has no extent of its own, a person is named once, and a review
is an article. The language stays the local step's (724 disagreements on the review list), and the 1,473 OCR fixes
that pass the word counts stay proposals. Of the parsed entries, 26,191 change type (most "other" that is a book),
32,116 change title (mostly a subtitle split off) and 4,904 change year. The translations go into the record
(`translations`) and the search index, after a marker, so a hit found only through one says so; they are not shown. Afterwards (all steps rerun on a fresh build): 15,500 entries typed "other" become 115; 12,248 more books; 17,317 more extents and 12,089 more publishers; 5,127 more articles with a journal id (1,489 journals; place names and volumes the parser took for journals, such as "Brussel" or "Dans", are gone, and journals it missed, such as Le Guetteur wallon, are found); 2,291 more entries with a year. A few matches that hung on the parser's type or volume are lost (51 KBR links, 13 DOIs, 169 ORCIDs). The site grows from 286 to 387 MB (the fragments carry the translations).

## 6. Not in this phase

Places (first version done 31 Oct), language detection (done 2 Nov, see §5b), embedding-based similar items (done 25 Oct; TF-IDF neighbours are in E8), PDF page links for
1952–2007, XLSX/CSV export, an advanced search form with several fields at once (E5 offers one field at a time), person/journal identification, the map. They stay in the internal project plan and `docs/PROTOTYPE_SPEC.md` P4–P6
for the next phase.
