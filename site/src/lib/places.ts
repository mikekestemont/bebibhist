// Where an entry's places come from (Luc François, 24 Dec 2026): "index", a printed place index (the volumes of
// 1993–2007), or "title", suggested from the title. The map counts them apart, and a search can ask for one.

export type PlaceOrigin = "" | "index" | "title";

/** A place's counts as places.json has them: ``n`` and ``p`` all entries, ``t`` and ``pt`` those from the title. */
export interface PlaceCounts {
  n: number;
  p?: Record<string, number>;
  t?: number;
  pt?: Record<string, number>;
}

/** A place's count of one origin ("" both), in all or in one period. */
export function originCount(place: PlaceCounts, origin: PlaceOrigin | string, period = ""): number {
  const all = period ? place.p?.[period] || 0 : place.n;
  const fromTitle = period ? place.pt?.[period] || 0 : place.t || 0;
  return origin === "title" ? fromTitle : origin === "index" ? all - fromTitle : all;
}

/** The origins of an entry's places: "index" for a place not in ``place_suggested``, "title" for one in it. */
export function placeOrigins(record: { place_ids?: string[] | null; place_suggested?: string[] | null }): PlaceOrigin[] {
  const suggested = new Set(record.place_suggested || []);
  const ids = record.place_ids || [];
  const origins: PlaceOrigin[] = [];
  if (ids.some((id) => !suggested.has(id))) origins.push("index");
  if (ids.some((id) => suggested.has(id))) origins.push("title");
  return origins;
}
