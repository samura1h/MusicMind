// Математична модель з розділу 5 ARCHITECTURE.md (формули 2.1–2.8).
// На фронтенді — для демо без бекенду. На бекенді ці самі функції житимуть
// у services/math_model.py; результати мають збігатися.

import type { Album, Artist, Listen, Rating, TagWeight } from "@/api/types";

export const MIN_VOTES = 5; // m — поріг довіри у формулі (2.1)
export const LISTEN_WEIGHT = 0.5; // β — вага прослуховувань у формулі (2.2)
const PICKED_ARTIST = 5; // вибраний артист важить як альбом з оцінкою 5
const PICKED_GENRES = 0.5;
const UNPOPULAR = 0.1;
const NOT_MEASURED = 0.3; // популярність альбому, про який Last.fm ще не сказав
export const NEUTRAL = 2.5; // середина шкали
/** C формули (2.7): альбом без голосів однодумців. Не середня по сайту, бо її зсувають інші люди. */
export const USUAL = 3.5;
const REPEAT = 0.85; // кожна наступна порада з тієї ж причини важить менше
const SPREAD_TOP = 60;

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

/** (2.2) Особиста вага альбому: оцінка відносно середини шкали + прослуховування. */
export function personalWeight(
  score: number | undefined,
  plays: number,
  maxPlays: number,
  beta = LISTEN_WEIGHT,
) {
  const ratingPart = score === undefined ? 0 : (score - NEUTRAL) / NEUTRAL;
  const listenPart = maxPlays > 0 ? (beta * Math.log(1 + plays)) / Math.log(1 + maxPlays) : 0;
  return ratingPart + listenPart;
}

export type TasteVector = Record<string, number>;

/** Ваги жанрів відносно головного: альбом з одним приблизним жанром важить не менше за інші. */
function shares(tags: TagWeight[]) {
  const top = Math.max(0, ...tags.map((t) => t.weight));
  return top > 0 ? tags.map((t) => [t.tag, t.weight / top] as const) : [];
}

/** (2.3) Профіль смаку: сума особистих ваг альбомів, помножених на вагу жанрового тегу. */
export function tasteVector(ratings: Rating[], listens: Listen[], albumsById: Map<string, Album>): TasteVector {
  const maxPlays = Math.max(0, ...listens.map((l) => l.plays));
  const scoreBy = new Map(ratings.map((r) => [r.albumId, r.score]));
  const playsBy = new Map(listens.map((l) => [l.albumId, l.plays]));
  const ids = new Set([...scoreBy.keys(), ...playsBy.keys()]);
  const vec: TasteVector = {};
  for (const id of ids) {
    const album = albumsById.get(id);
    if (!album) continue;
    const q = personalWeight(scoreBy.get(id), playsBy.get(id) ?? 0, maxPlays);
    for (const [tag, share] of shares(album.tags)) vec[tag] = (vec[tag] ?? 0) + q * share;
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

/** (2.5) Мейнстримність: середня популярність альбомів (Last.fm або Deezer) у логарифмічній шкалі,
 *  нормована між найменш і найбільш популярним альбомом каталогу (0 — андеграунд, 1 — хіти). */
export function mainstream(albumIds: string[], albumsById: Map<string, Album>, minListeners: number, maxListeners: number) {
  const lo = Math.log10(minListeners), hi = Math.log10(maxListeners);
  const vals = albumIds
    .map((id) => albumsById.get(id)?.listeners)
    .filter((x): x is number => !!x)
    .map((l) => (hi > lo ? (Math.log10(l) - lo) / (hi - lo) : 0));
  return vals.length ? mean(vals) : null; // null — ще не виміряно, і це не андеграунд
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

/** G формули (2.7) і жанр, який її дав: наскільки людина любить найближчий їй жанр альбому. */
export function genreMatch(taste: TasteVector, tags: TagWeight[], rarity: Record<string, number>) {
  const loved = Object.fromEntries(Object.entries(taste).filter(([, x]) => x > 0).map(([tag, x]) => [tag, x * (rarity[tag] ?? 1)]));
  const top = Math.max(0, ...Object.values(loved));
  let value = 0, genre = "";
  for (const { tag, weight } of tags) {
    const part = top ? ((loved[tag] ?? 0) / top) * Math.min(1, weight / 100) : 0;
    if (part > value) [value, genre] = [part, tag];
  }
  return { value, genre };
}

/** P формули (2.7): шкала (2.5) від 0.1 до 1. */
export function popularity(listeners: number, minListeners: number, maxListeners: number) {
  if (listeners <= 0 || maxListeners <= 0) return NOT_MEASURED;
  const lo = Math.log10(minListeners), hi = Math.log10(maxListeners);
  return UNPOPULAR + (1 - UNPOPULAR) * (hi > lo ? (Math.log10(listeners) - lo) / (hi - lo) : 1);
}

/** w формули (2.7): те, що людині сподобалося; багато низьких оцінок не роблять артиста улюбленим. */
export const favoriteWeight = (scores: number[], plays: number[]) =>
  scores.reduce((sum, s) => sum + Math.max(0, 2 * (s - NEUTRAL)), 0) + plays.reduce((sum, n) => sum + Math.log(1 + n), 0);

/** WR формули (2.7): формула (2.1), де голос важить стільки, наскільки смак його автора близький до смаку людини. */
export function personalRating(votes: (readonly [similarity: number, score: number])[], globalAvg: number) {
  const total = votes.reduce((sum, [s]) => sum + s, 0);
  if (total <= 0) return globalAvg;
  return weightedRating(votes.reduce((sum, [s, score]) => sum + s * score, 0) / total, total, globalAvg);
}

/** Порядок порад: один жанр чи улюбленець не займає всі місця, а артист трапляється щонайбільше двічі. */
export function spread<T extends { score: number; reason: string; album: Album }>(items: T[]): T[] {
  const reasons = new Map<string, number>(), artists = new Map<string, number>();
  const order: T[] = [];
  let left = items;
  for (;;) {
    left = left.filter((x) => (artists.get(x.album.artistId) ?? 0) < 2);
    if (!left.length) return order;
    let best = left[0];
    if (order.length < SPREAD_TOP) {
      let top = -1;
      for (const x of left) {
        const value = x.score * REPEAT ** ((reasons.get(x.reason) ?? 0) + (artists.get(x.album.artistId) ?? 0));
        if (value > top) [top, best] = [value, x];
      }
    }
    left = left.filter((x) => x !== best);
    order.push(best);
    reasons.set(best.reason, (reasons.get(best.reason) ?? 0) + 1);
    artists.set(best.album.artistId, (artists.get(best.album.artistId) ?? 0) + 1);
  }
}

/** T і w формули (2.7) разом з артистами, яких людина вибрала сама. */
export function withPicked(vector: TasteVector, favorites: (readonly [id: string, weight: number])[], picked: Artist[]) {
  const vec = { ...vector };
  const weights = new Map(favorites);
  for (const a of picked) {
    weights.set(a.id, (weights.get(a.id) ?? 0) + PICKED_ARTIST);
    for (const [tag, share] of shares(a.tags)) vec[tag] = (vec[tag] ?? 0) + PICKED_GENRES * share;
  }
  return { vector: vec, favorites: [...weights].sort((a, b) => b[1] - a[1]) };
}

/** (2.7) Оцінка рекомендації: популярне в жанрах людини + схожість артиста + оцінки людей із близьким смаком.
 *  Схожість артиста зростає з кожним улюбленцем, на якого він схожий, і з тим, наскільки той улюблений. */
export function recommendationScore(
  taste: TasteVector,
  album: Album,
  favorites: (readonly [id: string, weight: number])[],
  artistsById: Map<string, Artist>,
  weighted: number,
  rarity: Record<string, number>,
  popular: number,
) {
  const match = genreMatch(taste, album.tags, rarity);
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
  const byGenre = 0.6 * match.value * popular, byArtist = 0.2 * sim;
  return {
    score: byGenre + byArtist + 0.2 * (weighted / 5), genre: match.value, tag: match.genre, sim,
    closest: byArtist > byGenre ? closest : undefined, // що важить більше, те й пояснює пораду
  };
}
