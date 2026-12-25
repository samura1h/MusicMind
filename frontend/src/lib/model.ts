// Математична модель з розділу 5 ARCHITECTURE.md (формули 2.1–2.7).
// На фронтенді — для демо без бекенду. На бекенді ці самі функції житимуть
// у services/math_model.py; результати мають збігатися.

import type { Album, Artist, Listen, Rating, TagWeight } from "@/api/types";

export const MIN_VOTES = 5; // m — поріг довіри у формулі (2.1)
export const LISTEN_WEIGHT = 0.5; // β — вага прослуховувань у формулі (2.2)

/** (2.1) Зважений рейтинг: тягне альбом з малою кількістю оцінок до середньої по системі. */
export function weightedRating(avg: number, votes: number, globalAvg: number, m = MIN_VOTES) {
  if (votes === 0) return globalAvg;
  return (votes / (votes + m)) * avg + (m / (votes + m)) * globalAvg;
}

/** Розподіл оцінок по 10 кошиках (0.5 … 5.0) для хвилі оцінок. */
export function distribution(scores: number[]) {
  const buckets = Array<number>(10).fill(0);
  for (const s of scores) buckets[Math.round(s * 2) - 1] += 1;
  return buckets;
}

const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);

/** (2.2) Особиста вага альбому: оцінка відносно своєї середньої + прослуховування. */
export function personalWeight(
  score: number | undefined,
  userAvg: number,
  plays: number,
  maxPlays: number,
  beta = LISTEN_WEIGHT,
) {
  const ratingPart = score === undefined ? 0 : (score - userAvg) / 2.5;
  const listenPart = maxPlays > 0 ? (beta * Math.log(1 + plays)) / Math.log(1 + maxPlays) : 0;
  return ratingPart + listenPart;
}

export type TasteVector = Record<string, number>;

/** (2.3) Профіль смаку: сума особистих ваг альбомів, помножених на вагу жанрового тегу. */
export function tasteVector(ratings: Rating[], listens: Listen[], albumsById: Map<string, Album>): TasteVector {
  const userAvg = mean(ratings.map((r) => r.score));
  const maxPlays = Math.max(0, ...listens.map((l) => l.plays));
  const scoreBy = new Map(ratings.map((r) => [r.albumId, r.score]));
  const playsBy = new Map(listens.map((l) => [l.albumId, l.plays]));
  const ids = new Set([...scoreBy.keys(), ...playsBy.keys()]);
  const vec: TasteVector = {};
  for (const id of ids) {
    const album = albumsById.get(id);
    if (!album) continue;
    const q = personalWeight(scoreBy.get(id), userAvg, playsBy.get(id) ?? 0, maxPlays);
    for (const { tag, weight } of album.tags) vec[tag] = (vec[tag] ?? 0) + q * (weight / 100);
  }
  return vec;
}

const norm = (v: Record<string, number>) => Math.sqrt(Object.values(v).reduce((a, x) => a + x * x, 0));

export function cosine(a: Record<string, number>, b: Record<string, number>) {
  const na = norm(a), nb = norm(b);
  if (!na || !nb) return 0;
  let dot = 0;
  for (const k of Object.keys(a)) if (k in b) dot += a[k] * b[k];
  return dot / (na * nb);
}

export const tagsToVector = (tags: TagWeight[]) =>
  Object.fromEntries(tags.map((t) => [t.tag, t.weight / 100]));

/** (2.4) Різноманітність смаку: нормована ентропія Шеннона, 0 — один жанр, 1 — усе порівну. */
export function diversity(vec: TasteVector) {
  const pos = Object.values(vec).filter((x) => x > 0);
  if (pos.length < 2) return 0;
  const sum = pos.reduce((a, b) => a + b, 0);
  const h = -pos.reduce((acc, x) => acc + (x / sum) * Math.log(x / sum), 0);
  return h / Math.log(pos.length);
}

/** (2.5) Мейнстримність: середня популярність альбомів на Last.fm у логарифмічній шкалі,
 *  нормована між найменш і найбільш популярним альбомом каталогу (0 — андеграунд, 1 — хіти). */
export function mainstream(albumIds: string[], albumsById: Map<string, Album>, minListeners: number, maxListeners: number) {
  const lo = Math.log10(minListeners), hi = Math.log10(maxListeners);
  const vals = albumIds
    .map((id) => albumsById.get(id)?.lastfmListeners)
    .filter((x): x is number => !!x)
    .map((l) => (hi > lo ? (Math.log10(l) - lo) / (hi - lo) : 0));
  return mean(vals);
}

function pearson(a: number[], b: number[]) {
  const ma = mean(a), mb = mean(b);
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < a.length; i++) {
    num += (a[i] - ma) * (b[i] - mb);
    da += (a[i] - ma) ** 2;
    db += (b[i] - mb) ** 2;
  }
  return da && db ? num / Math.sqrt(da * db) : 0;
}

/** (2.6) Сумісність смаку двох користувачів, 0–1. */
export const positivePart = (v: TasteVector): TasteVector =>
  Object.fromEntries(Object.entries(v).filter(([, x]) => x > 0));

export function compatibility(vecA: TasteVector, vecB: TasteVector, ratingsA: Rating[], ratingsB: Rating[]) {
  // Порівнюємо те, що людям подобається: від'ємні компоненти профілю не враховуємо
  const cos = Math.max(0, cosine(positivePart(vecA), positivePart(vecB)));
  const byB = new Map(ratingsB.map((r) => [r.albumId, r.score]));
  const common = ratingsA.filter((r) => byB.has(r.albumId));
  if (common.length < 5) return { score: cos, cosine: cos, pearson: null as number | null, common: common.length };
  const r = pearson(common.map((x) => x.score), common.map((x) => byB.get(x.albumId)!));
  return { score: 0.6 * cos + 0.4 * ((1 + r) / 2), cosine: cos, pearson: r, common: common.length };
}

/** Рідкісність жанрів (IDF): жанр, який є в половини альбомів, мало каже про смак людини. */
export function tagRarity(albums: Album[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const a of albums) for (const { tag } of a.tags) counts[tag] = (counts[tag] ?? 0) + 1;
  const total = albums.filter((a) => a.tags.length).length;
  return Object.fromEntries(Object.entries(counts).map(([tag, n]) => [tag, Math.log(1 + total / n)]));
}

const scale = (v: Record<string, number>, rarity: Record<string, number>) =>
  Object.fromEntries(Object.entries(v).map(([tag, x]) => [tag, x * (rarity[tag] ?? 1)]));

/** (2.7) Оцінка рекомендації: жанрова схожість + схожість артиста + зважений рейтинг.
 *  Схожість артиста зростає з кожним улюбленцем, на якого він схожий, і з тим, наскільки той улюблений. */
export function recommendationScore(
  taste: TasteVector,
  album: Album,
  favorites: (readonly [id: string, weight: number])[],
  artistsById: Map<string, Artist>,
  weighted: number,
  rarity: Record<string, number>,
) {
  const genre = Math.max(0, cosine(scale(taste, rarity), scale(tagsToVector(album.tags), rarity)));
  const top = Math.max(0, ...favorites.map(([, w]) => w));
  let miss = 1, best = 0;
  let closest: Artist | undefined;
  for (const [favId, weight] of favorites) {
    const fav = artistsById.get(favId);
    const m = fav?.similar.find((s) => s.artistId === album.artistId)?.match ?? 0;
    const part = top > 0 ? (m * weight) / top : 0;
    miss *= 1 - part;
    if (part > best) [best, closest] = [part, fav];
  }
  const sim = 1 - miss;
  const score = 0.5 * genre + 0.3 * sim + 0.2 * (weighted / 5);
  return { score, genre, sim, closest };
}
