// Unit tests for the query language (phrases, OR, NOT) and how its hits are combined. Run with:
// node --experimental-strip-types --test tests/
import assert from "node:assert/strict";
import { test } from "node:test";

import { combinePages } from "../src/lib/searcher.ts";
import { holdsPhrase, parseQuery, phraseWords } from "../src/lib/syntax.ts";

test("a query without the syntax runs as before", () => {
  const parsed = parseQuery("België en Congo");
  assert.equal(parsed.operators, false);
  assert.deepEqual(parsed.groups, [{ text: "België en Congo", phrases: [] }]);
  assert.deepEqual(parsed.exclude, []);
});

test("a phrase between straight or curly quotes is kept in order (Luc François)", () => {
  for (const query of ['"België en Congo"', "“België en Congo”", "„België en Congo“", "« België en Congo »"]) {
    const parsed = parseQuery(query);
    assert.equal(parsed.operators, true, query);
    assert.deepEqual(parsed.groups[0].phrases, [["belgie", "en", "congo"]], query);
  }
  assert.deepEqual(parseQuery('"suffrage des femmes" Liège').groups, [{ text: "suffrage des femmes Liège", phrases: [["suffrage", "des", "femmes"]] }]);
  // A quote left open closes at the end; a phrase of one word is a word.
  assert.deepEqual(parseQuery('"suffrage des').groups[0].phrases, [["suffrage", "des"]]);
  assert.deepEqual(parseQuery('"Congo"').groups[0].phrases, []);
});

test("OR splits the alternatives, in three languages and in capitals only", () => {
  assert.deepEqual(parseQuery("vrouwenkiesrecht OR \"suffrage féminin\" OF stemrecht").groups.map((group) => group.text), ["vrouwenkiesrecht", "suffrage féminin", "stemrecht"]);
  assert.equal(parseQuery("Congo OU Rwanda").groups.length, 2);
  // Lower case is a word of a title: "or", "of", "ou".
  assert.equal(parseQuery("to be or not").operators, false);
  assert.equal(parseQuery("geschiedenis of Vlaanderen").groups.length, 1);
  // AND is what a search does anyway.
  assert.deepEqual(parseQuery("Congo AND Belgique").groups, [{ text: "Congo Belgique", phrases: [] }]);
});

test("NOT, BUT NOT, SAUF, NIET and a leading minus leave a word out", () => {
  for (const query of ["Congo NOT Rwanda", "Congo BUT NOT Rwanda", "Congo SAUF Rwanda", "Congo NIET Rwanda", "Congo -Rwanda"]) {
    const parsed = parseQuery(query);
    assert.deepEqual(parsed.groups, [{ text: "Congo", phrases: [] }], query);
    assert.deepEqual(parsed.exclude, ["Rwanda"], query);
  }
  // A hyphen inside a word is no minus.
  assert.equal(parseQuery("Anne-Laure").operators, false);
  // NOT before a phrase leaves out the records with all its words.
  assert.deepEqual(parseQuery('Congo NOT "Force publique"').exclude, ["force publique"]);
  // Only words to leave out: no words to find.
  assert.deepEqual(parseQuery("-Rwanda").groups, [{ text: "", phrases: [] }]);
});

test("a phrase is found in order, in one text, as the index splits words", () => {
  assert.deepEqual(phraseWords("L’Athénée royal de Mons"), ["athenee", "royal", "de", "mons"]);
  assert.equal(holdsPhrase(["Le suffrage des femmes en Belgique"], ["suffrage", "des", "femmes"]), true);
  assert.equal(holdsPhrase(["Les femmes et le suffrage des hommes"], ["suffrage", "des", "femmes"]), false);
  // Not across two fields.
  assert.equal(holdsPhrase(["België en", "Congo"], ["belgie", "en", "congo"]), false);
  assert.equal(holdsPhrase([undefined, "BELGIË EN CONGO, 1908"], ["belgie", "en", "congo"]), true);
});

test("OR adds hits once, in order; NOT and a phrase's hits narrow them", () => {
  const pages = (...list: number[]) => Uint32Array.from(list);
  assert.deepEqual(Array.from(combinePages(pages(3, 1), [pages(1, 7, 2)], [])), [3, 1, 7, 2]);
  assert.deepEqual(Array.from(combinePages(pages(3, 1, 7), [], [pages(1), pages(9, 7)])), [3]);
  assert.deepEqual(Array.from(combinePages(pages(3, 1, 7), [], [], [7, 3])), [3, 7]);
  assert.deepEqual(Array.from(combinePages(pages(3, 1), [pages(2)], [pages(1)], [2])), [2]);
});
