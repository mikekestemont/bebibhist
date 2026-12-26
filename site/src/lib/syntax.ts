// The query language of the search bar (Luc François, 24 Dec 2026): a phrase between quotes, OR between
// alternatives, NOT or a leading "-" before a word to leave out, in English, Dutch and French. Everything is computed
// from the index as it is: OR and NOT combine the hits of several word searches (searcher.ts), and a phrase is checked
// afterwards in the record's own text (``holdsPhrase``), since the index keeps no word order.

/** One alternative of a query: its words (those of its phrases included) and its phrases, each as folded words. */
export interface QueryGroup {
  text: string;
  phrases: string[][];
}

export interface ParsedQuery {
  /** The alternatives, at least one; a query without OR has one. */
  groups: QueryGroup[];
  /** The words to leave out. */
  exclude: string[];
  /** Whether the query uses any of the syntax: without it, the search runs as before. */
  operators: boolean;
}

/** Operators are written in capitals, so that "of", "en", "et" and "or" in a title stay words. */
const OR = new Set(["OR", "OF", "OU"]);
const AND = new Set(["AND", "EN", "ET"]);
const NOT = new Set(["NOT", "NIET", "SAUF", "ZONDER", "SANS"]);
const QUOTES = /["“”„«»]/;

function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** The words of a text as the index has them: folded, split at anything not a letter or digit, of two letters or more. */
export function phraseWords(text: string): string[] {
  return (fold(text).match(/[\p{L}\p{N}]+/gu) || []).filter((word) => word.length > 1);
}

/** The query in its parts. A quote left open closes at the end. */
export function parseQuery(query: string): ParsedQuery {
  const groups: QueryGroup[] = [{ text: "", phrases: [] }];
  const exclude: string[] = [];
  let operators = false;
  let negate = false;
  const add = (part: string) => {
    const group = groups[groups.length - 1];
    group.text = group.text ? `${group.text} ${part}` : part;
  };
  // Phrases and the stretches between them.
  const pieces = query.split(QUOTES);
  pieces.forEach((piece, index) => {
    if (index % 2 === 1) {
      const words = phraseWords(piece);
      if (!words.length) return;
      operators = true;
      if (negate) {
        // NOT "a phrase" leaves out the records with all its words: the nearest the index can do.
        exclude.push(words.join(" "));
        negate = false;
        return;
      }
      add(piece.trim());
      if (words.length > 1) groups[groups.length - 1].phrases.push(words);
      return;
    }
    const tokens = piece.split(/\s+/).filter(Boolean);
    for (let at = 0; at < tokens.length; at += 1) {
      const token = tokens[at];
      if (token === "BUT" && tokens[at + 1] === "NOT") continue;
      if (OR.has(token)) {
        operators = true;
        negate = false;
        if (groups[groups.length - 1].text) groups.push({ text: "", phrases: [] });
        continue;
      }
      if (AND.has(token)) {
        operators = true;
        continue;
      }
      if (NOT.has(token)) {
        operators = true;
        negate = true;
        continue;
      }
      if (/^-[\p{L}\p{N}]/u.test(token)) {
        operators = true;
        exclude.push(token.slice(1));
        negate = false;
        continue;
      }
      if (negate) {
        exclude.push(token);
        negate = false;
        continue;
      }
      add(token);
    }
  });
  const kept = groups.filter((group) => group.text);
  return { groups: kept.length ? kept : [{ text: "", phrases: [] }], exclude, operators };
}

/** Whether ``words`` stand one after the other, in this order, somewhere in ``texts`` (each text on its own). */
export function holdsPhrase(texts: (string | undefined)[], words: string[]): boolean {
  if (!words.length) return true;
  for (const text of texts) {
    if (!text) continue;
    const list = phraseWords(text);
    for (let at = 0; at + words.length <= list.length; at += 1) {
      if (words.every((word, offset) => list[at + offset] === word)) return true;
    }
  }
  return false;
}
