// Unit tests for the origin of places (printed index or title). Run with: node --experimental-strip-types --test tests/
import assert from "node:assert/strict";
import { test } from "node:test";

import { originCount, placeOrigins } from "../src/lib/places.ts";

test("an entry's places are from the printed index unless suggested from the title", () => {
  assert.deepEqual(placeOrigins({ place_ids: ["nis:44021"], place_suggested: [] }), ["index"]);
  assert.deepEqual(placeOrigins({ place_ids: ["nis:44021"], place_suggested: ["nis:44021"] }), ["title"]);
  assert.deepEqual(placeOrigins({ place_ids: ["nis:44021", "nis:31005"], place_suggested: ["nis:31005"] }), ["index", "title"]);
  assert.deepEqual(placeOrigins({ place_ids: null, place_suggested: null }), []);
});

test("the map counts a place's entries by origin, in all and per period", () => {
  const gent = { n: 100, p: { medieval: 30, contemporary: 70 }, t: 40, pt: { medieval: 10 } };
  assert.equal(originCount(gent, ""), 100);
  assert.equal(originCount(gent, "title"), 40);
  assert.equal(originCount(gent, "index"), 60);
  assert.equal(originCount(gent, "index", "medieval"), 20);
  assert.equal(originCount(gent, "title", "contemporary"), 0);
  // A place with no entry from a title has no t.
  assert.equal(originCount({ n: 5 }, "index"), 5);
  assert.equal(originCount({ n: 5 }, "title"), 0);
});
