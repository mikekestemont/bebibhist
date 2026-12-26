// Searches that must keep working, run against a built site before every deploy:
//   npx vite preview --port 4173 --base /bebibhist/   (then)   npm run check -- http://localhost:4173/bebibhist/
// Each check opens a fresh page, as a first visitor would. Counts are ranges, so a new data release does not break
// them; a check also fails when its first search takes longer than LIMIT_MS, and when the page or its search worker
// reports an error or misses a file of the search index.
//
// The site must be served under a path, as GitHub Pages serves it (/bebibhist/): at the root, a file looked for at
// the root is found, and the checks once passed while no search resolved on the published site (8 Nov 2026).
import { chromium } from "playwright";

const base = (process.argv[2] || "http://localhost:4173/bebibhist/").replace(/\/?$/, "/");
if (new URL(base).pathname === "/") {
  console.error(`Serve the site under a path, as GitHub Pages does (vite preview --base /bebibhist/), not at ${base}`);
  process.exit(2);
}
const LIMIT_MS = 20000;

const checks = [
  // A plain word, the search that hung on the live site when the worker looked for the index at the root.
  { name: "a plain word (bruaene)", hash: "#/search?q=bruaene", count: [60, 150], contains: /Van Bruaene/ },
  { name: "a word between two index chunks (béguinages)", hash: "#/search?q=b%C3%A9guinages", count: [2700, 4200], first: /b[ée]guin|begijn/i },
  { name: "another such word (abbaye, also through the title translations)", hash: "#/search?q=abbaye", count: [4800, 7500] },
  { name: "without the title translations (gewoonterecht)", hash: "#/search?q=gewoonterecht&tr=off", count: [5, 12] },
  { name: "optional function words (guibert de gembloux)", hash: "#/search?q=guibert%20de%20gembloux", count: [10, 30], contains: /Guibert of Gembloux/ },
  { name: "author search (Rider)", hash: "#/search?q=rider&field=author", count: [10, 30], contains: /Galbert of Bruges/ },
  { name: "author search (Tollebeek)", hash: "#/search?q=tollebeek&field=author", count: [100, 200] },
  { name: "an initial narrows an author search (A. Tollebeek)", hash: "#/search?q=A.%20Tollebeek&field=author", count: [2, 5], lacks: /Tollebeek \(Jo\)/ },
  // The order is a file of its own (scripts/index-files.mjs); by relevance another entry comes first.
  { name: "a list sorted by year of publication, oldest first (Tollebeek)", hash: "#/search?q=tollebeek&field=author&sort=pubyear-asc", count: [100, 200], first: /mensonges/ },
  // Years without words, as the first page asks them (the editor, 17 Dec 2026): 3,931 of 1998 on 17 Dec.
  { name: "a year without words (1998)", hash: "#/search?q=&from=1998&to=1998", count: [3000, 5000] },
  // Two ticked types find either (6 of 24 Nov 2026: 5 chapters and a book); asked for together they found none.
  { name: "two types, either of them (chapter or book)", hash: "#/search?q=Kestemont+%28Mike%29&field=author&type=chapter&type=book", count: [5, 15] },
  // A name in all text lists what the name wrote or edited first (plan §4f, point 8): Bisschop's chapter in a volume
  // Vanthemsche edited (bhb:vs-1250412) was among his own work; now it follows the 145 of his own, at about 173.
  { name: "a name in all text, its own work first (Vanthemsche)", hash: "#/search?q=vanthemsche&per=100", count: [700, 1150], first: /Vanthemsche/, lacks: /Bisschop/ },
  // A name as an author link writes it is that person: not an entry whose Paul and whose Bertrand are two people.
  // Sébastien's feedback, 9 Nov 2026: an entry that prints no year shows the year of the data, marked as supplied;
  // and the year chart is as wide as the slider's track.
  { name: "a supplied year where none is printed (Rogghé, Eeklo)", hash: "#/search?q=rogghe%20silexdrager", count: [1, 5], contains: /Silexdrager[^]*1953/ },
  // In the line composed from the fields, that year is marked as supplied.
  { name: "the supplied year is marked (Rogghé, Eeklo)", hash: "#/search?q=rogghe%20silexdrager", selector: ".result .citation .derived", contains: /1953/ },
  { name: "the year chart as wide as its slider", hash: "#/search?q=gent", selector: ".years .hist", sameWidth: ".years .handles .track" },
  // A hand correction (data/curated/corrections.csv): the 2004 volume names him Johan.
  { name: "a corrected author (Deploige (Jeroen), Interiorización)", hash: "#/search?q=Deploige%20(Jeroen)&field=author&per=100", count: [25, 70], contains: /Interiorisaci/ },
  // A translation copied from a neighbouring title (plan §4h): "Deploige" found four other Vatican articles of 1979.
  { name: "no hits through a copied translation (Deploige)", hash: "#/search?q=deploige&per=100", count: [30, 80], lacks: /course à la guerre|nonciature Micara|question romaine/ },
  { name: "a person by name (Bertrand (Paul))", hash: "#/search?q=Bertrand%20(Paul)&field=author", count: [15, 30], lacks: /Bertrand \(Jean-Pierre\)/ },
  { name: "publication-year range (gent, 1990–1999)", hash: "#/search?q=gent&from=1990&to=1999", count: [500, 4000] },
  { name: "subject and period filters", hash: "#/search?theme=religious&period=medieval", count: [2800, 4500] },
  { name: "a record page (split chapter)", hash: "#/record/bhb%3A1996-13322-c5", selector: "main h1", contains: /Galbert/ },
  { name: "similar publications", hash: "#/similar/bhb%3Avs-1252259", selector: ".result", atLeast: 5 },
  // The classification's three parts (I., II., III.), with their names.
  { name: "browse by subject", hash: "#/browse", selector: ".tree > li", atLeast: 3, contains: /Bibliogra(?:f|ph)/ },
  // A subject of the classification, from the subject tree or a record's tag; a subject holds its sub-subjects.
  // Wider since 10 Nov 2026: old headings respelled from year to year, and the finance headings of 1993–2007, take this code.
  { name: "a subject of the classification (De financiën)", hash: "#/search?subject=III.D.2.b.5.", count: [450, 750] },
  { name: "a subject with its sub-subjects (Het economische leven, 1789–)", hash: "#/search?subject=III.D.2.b.", count: [9500, 15000] },
  { name: "place filter (Gent, indexed and from titles)", hash: "#/search?place=nis%3A44021", count: [2400, 3400] },
  { name: "a place suggested from the title", hash: "#/record/bhb%3A1995-11621", selector: ".tag-link.tag-suggested", contains: /Gh?ent|Gand/ },
  { name: "map of places", hash: "#/map", selector: ".map .place", atLeast: 1000 },
  { name: "journal filter (Biekorf, all spellings)", hash: "#/search?journal=t%3Abiekorf&journalTitle=Biekorf", count: [1500, 2200] },
  { name: "a matched DOI on a record page", hash: "#/record/bhb%3Avs-1180580", selector: "a.derived[href^='https://doi.org/']", contains: /10\.1484/ },
  // A word that is not in the index finds nothing at once (it used to match every word with its prefix, in 11 s).
  { name: "did you mean (vanthemse)", hash: "#/search?q=vanthemse&field=author", selector: ".did-you-mean", contains: /Vanthemsche/, limitMs: 5000 },
  // The reviewer's report of 9 Nov 2026. A word is matched whole: Brugge does not find a Wespelaar bridge article.
  // Whole words come first (Mike, 10 Nov 2026): the entries found only through a longer word follow them.
  { name: "whole words first (Brugge, the bridges after)", hash: "#/search?q=Brugge", count: [5200, 8200], lacks: /Wespelaarse bruggen/ },
  { name: "whole words only, when asked (abbaye)", hash: "#/search?q=abbaye&match=whole", count: [2000, 3200] },
  { name: "longer words found when no word is whole (brugg)", hash: "#/search?q=brugg", count: [5000, 13000], contains: /brugge/i },
  { name: "a word with * finds the words it begins (brugg*)", hash: "#/search?q=brugg*", count: [5000, 7000] },
  // A word finds every longer word it begins, in however many index files they are: at least what the most common of them
  // finds (4,763 for nation, where national alone had 9,493; 24 Nov 2026).
  { name: "a word finds what its longer words find (nation, national)", hash: "#/search?q=nation", count: [10500, 16000], atLeastAs: "#/search?q=national&match=whole" },
  // It opened with every record that has a subject (213,181).
  { name: "a subject in an index file Pagefind cannot load (Diplomatieke geschiedenis)", hash: "#/search?subject=III.D.2.a.4.i.", count: [3200, 5200] },
  { name: "a word in an index file Pagefind cannot load (bibliothèque)", hash: "#/search?q=biblioth%C3%A8que&match=whole", count: [1700, 2600], contains: /biblioth/i },
  // A name with its particles is one name: van der Weyden finds Vander Weyden.
  { name: "a name with particles (van der Weyden, author)", hash: "#/search?q=van%20der%20Weyden&field=author", count: [3, 40], contains: /Weyden/ },
  { name: "particles alone begin a name (van der, author)", hash: "#/search?q=van%20der&field=author&per=100", count: [1500, 4000], lacks: /Derom \(|Dereere \(/ },
  // The map's count of a place is its search's (Bruges counted 36 entries twice).
  { name: "a place's count is the map's (Bruges)", hash: "#/search?place=nis%3A31005", count: [2500, 4000], samePlace: "nis:31005" },
  // A search begun while another runs shows its own list and counts, not the first one's.
  { name: "a second search replaces the first (Les partis, then World Wars)", hash: "#/search?subject=III.D.2.a.2.b.1.", then: "#/search?topic=r1.15", count: [7000, 8500], lacks: /N-VA|Lahaut/ },
  { name: "a missing journal is not shown as a title", hash: "#/record/bhb%3Avs-1191434", selector: ".fields", lacks: /not in the export\]|niet in de export\]|absent de l’export\]/ },
  { name: "the same chapter in two volumes is one record", hash: "#/record/bhb%3A2003-43255", selector: ".also-listed", contains: /Jacquemin/ },
  // Luc François's tests (24 Dec 2026): a phrase, OR, NOT, the publisher, the places apart by origin, and a line
  // composed from the fields where the volume printed "Ibid." (on the build of 13 Dec: 1, 4,643, 14, 1,070 and 2,299).
  { name: "a phrase between quotes (\"suffrage des femmes\")", hash: "#/search?q=%22suffrage%20des%20femmes%22", count: [1, 4], contains: /suffrage des femmes/i },
  { name: "a phrase in curly quotes, checked in the first hits (“België en Congo”)", hash: "#/search?q=%E2%80%9CBelgi%C3%AB%20en%20Congo%E2%80%9D", count: [350, 700], first: /Belgi[ëe] en Congo/i },
  { name: "a note says the phrase was checked in the first hits only (“België en Congo”)", hash: "#/search?q=%E2%80%9CBelgi%C3%AB%20en%20Congo%E2%80%9D", selector: ".match-notes", contains: /exact phrase was checked|exacte woordgroep|expression exacte/ },
  { name: "NOT leaves a word out (Congo NOT Rwanda)", hash: "#/search?q=Congo%20NOT%20Rwanda&per=100", count: [3800, 6000], lacks: /Rwanda/ },
  { name: "a minus leaves a word out as NOT does (Congo -Rwanda)", hash: "#/search?q=Congo%20-Rwanda", count: [3800, 6000], atLeastAs: "#/search?q=Congo%20NOT%20Rwanda" },
  { name: "OR finds either (Brugge OF Gent)", hash: "#/search?q=Brugge%20OF%20Gent", count: [14000, 22000], atLeastAs: "#/search?q=Gent" },
  { name: "the publisher field (Athenaeum)", hash: "#/search?q=athenaeum&field=publisher", count: [8, 30], contains: /Athenaeum/ },
  { name: "the series field searches the series (Standen en Landen)", hash: "#/search?q=Standen%20en%20Landen&field=series", count: [60, 200] },
  { name: "places from the printed index only (Gent)", hash: "#/search?place=nis%3A44021&from=index", count: [800, 1400] },
  { name: "places suggested from titles only (Gent)", hash: "#/search?place=nis%3A44021&from=title", count: [1700, 2900] },
  { name: "an Ibid. line names its journal (Sertyn 1975)", hash: "#/record/bhb%3A1975-25386", selector: "main .citation", contains: /Hand\. van het/, lacks: /Ibid/ },
  { name: "the printed line stays under the composed one (Sertyn 1975)", hash: "#/record/bhb%3A1975-25386", selector: ".as-printed", contains: /Ibid\., pp\. 263/ },
];

// BHB_BROWSER=chrome uses the installed Chrome where Playwright's own browser is not downloaded.
const browser = await chromium.launch(process.env.BHB_BROWSER ? { channel: process.env.BHB_BROWSER } : {});
let failed = 0;
for (const check of checks) {
  const page = await browser.newPage();
  const started = Date.now();
  let problem = "";
  // Errors of the page and of Pagefind's worker (whose console and requests Playwright reports on the page too),
  // and files of the search index that could not be fetched.
  const errors = [];
  const note = (text) => errors.push(String(text).split("\n")[0]);
  page.on("pageerror", (error) => note(`page error: ${error.message}`));
  page.on("console", (message) => message.type() === "error" && note(`console: ${message.text()}`));
  page.on("worker", (worker) => worker.on("console", (message) => message.type() === "error" && note(`worker: ${message.text()}`)));
  page.on("response", (response) => response.url().includes("/pagefind/") && response.status() >= 400 && note(`${response.status()} ${response.url()}`));
  page.on("requestfailed", (request) => request.url().includes("/pagefind/") && note(`failed ${request.url()}`));
  try {
    await page.goto(base + check.hash);
    // A second search started while the first still runs: the list and counts must be the second's.
    if (check.then) {
      await page.waitForTimeout(check.after ?? 1500);
      await page.evaluate((hash) => { location.hash = hash; }, check.then);
    }
    if (check.count) {
      await page.waitForSelector(".count", { timeout: LIMIT_MS });
      const text = await page.textContent(".count");
      const count = Number((text || "").replace(/[^\d]/g, ""));
      if (count < check.count[0] || count > check.count[1]) problem = `count ${count} outside ${check.count.join("–")}`;
      if (!problem && check.first) {
        const first = await page.textContent(".result .citation");
        if (!check.first.test(first || "")) problem = `first hit "${(first || "").slice(0, 60)}" does not match ${check.first}`;
      }
      if (!problem && check.contains) {
        const all = (await page.locator(".result .citation").allTextContents()).join(" ");
        if (!check.contains.test(all)) problem = `no hit matches ${check.contains}`;
      }
      if (!problem && check.lacks) {
        const all = (await page.locator(".result .citation").allTextContents()).join(" ");
        if (check.lacks.test(all)) problem = `a hit matches ${check.lacks}`;
      }
      if (!problem && check.atLeastAs) {
        const other = await browser.newPage();
        await other.goto(base + check.atLeastAs);
        await other.waitForSelector(".count", { timeout: LIMIT_MS });
        const least = Number(((await other.textContent(".count")) || "").replace(/[^\d]/g, ""));
        await other.close();
        if (count < least) problem = `count ${count}, fewer than the ${least} of ${check.atLeastAs}`;
      }
      if (!problem && check.samePlace) {
        const places = await (await fetch(new URL("places.json", base))).json();
        const expected = places[check.samePlace]?.n;
        if (count !== expected) problem = `count ${count}, the map says ${expected}`;
      }
    } else {
      await page.waitForSelector(check.selector, { timeout: check.limitMs || LIMIT_MS });
      if (check.atLeast) {
        const found = await page.locator(check.selector).count();
        if (found < check.atLeast) problem = `${found} × ${check.selector}, expected at least ${check.atLeast}`;
      }
      if (!problem && check.sameWidth) {
        const width = async (selector) => (await page.locator(selector).first().boundingBox())?.width ?? 0;
        const [one, two] = [await width(check.selector), await width(check.sameWidth)];
        if (Math.abs(one - two) > 2) problem = `${check.selector} is ${Math.round(one)} px wide, ${check.sameWidth} ${Math.round(two)} px`;
      }
      if (!problem && check.contains) {
        const text = await page.textContent(check.selector);
        if (!check.contains.test(text || "")) problem = `"${(text || "").slice(0, 60)}" does not match ${check.contains}`;
      }
      if (!problem && check.lacks) {
        const text = await page.textContent(check.selector);
        if (check.lacks.test(text || "")) problem = `"${check.selector}" matches ${check.lacks}`;
      }
    }
  } catch (error) {
    problem = String(error.message || error).split("\n")[0];
  }
  if (errors.length) problem = errors[0] + (problem ? ` (then: ${problem})` : "");
  const took = Date.now() - started;
  if (!problem && took > LIMIT_MS) problem = `took ${took} ms`;
  console.log(`${problem ? "FAIL" : "ok  "} ${check.name} (${took} ms)${problem ? ` — ${problem}` : ""}`);
  failed += problem ? 1 : 0;
  await page.close();
}
await browser.close();
if (failed) {
  console.error(`${failed} of ${checks.length} search checks failed`);
  process.exit(1);
}
console.log(`all ${checks.length} search checks passed`);
