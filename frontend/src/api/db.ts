// Шар даних: перетворює знімок з бекенду на зручні для сторінок вибірки.
// Формули в lib/model.ts ті самі, що в backend/app/services/math_model.py.

import { useMemo } from "react";
import { useApp } from "@/store/app";
import { chosenFamilies, familyTags, genreFamily, hasTag, OTHER } from "@/lib/genreFamily";
import type { Album, AlbumStats, Artist, Snapshot, User } from "./types";
import {
  compatibility, cosine, distribution, diversity, favoriteWeight, mainstream, NEUTRAL, personalRating, popularity, positivePart, recommendationScore,
  spread, tagRarity, tasteVector, USUAL, withPicked,
} from "@/lib/model";

export const albumsById = new Map<string, Album>();
export const artistsById = new Map<string, Artist>();
export const usersById = new Map<string, User>();

export const artistOf = (album: Album) => artistsById.get(album.artistId)!;

const GUEST: User = { id: "", username: "", displayName: "гостю", role: "user", joined: "2026-01-01", hue: 30, favorites: [] };

function fill<T extends { id: string }>(map: Map<string, T>, rows: T[]) {
  map.clear();
  for (const row of rows) map.set(row.id, row);
}

function buildDb(data: Snapshot, notInterested: string[]) {
  const { albums, artists, ratings, following } = data;
  const users = data.users;
  fill(albumsById, albums);
  fill(artistsById, artists);
  fill(usersById, users);
  const me = data.me ?? GUEST;
  const ME_ID = me.id;
  const genres = data.me?.genres ?? [];
  const listeners = albums.map((a) => a.listeners).filter((x) => x > 0);
  const minListeners = Math.min(...listeners, Infinity);
  const maxListeners = Math.max(...listeners, 0);

  // У формулах і на картках і в чартах — бал з урахуванням пісень (2.8); у розподілі й на шкалі — те, що людина поставила
  const valued = ratings.map((r) => ({ ...r, score: r.value ?? r.score }));
  const valueBy = new Map(valued.map((r) => [`${r.userId}/${r.albumId}`, r.score]));
  const { reviews } = data;
  const mainOf = new Map(albums.flatMap((a) => a.editions.map((e) => [e.id, a.id] as const)));
  const valuesOf = (userId: string) => valued.filter((r) => r.userId === userId);
  const given = new Map<string, number[]>();
  for (const r of ratings) given.set(r.albumId, [...(given.get(r.albumId) ?? []), r.score]);
  const values = new Map<string, number[]>();
  for (const r of valued) values.set(r.albumId, [...(values.get(r.albumId) ?? []), r.score]);
  const all = valued.map((r) => r.score);
  const globalAvg = all.length ? all.reduce((a, b) => a + b, 0) / all.length : 0;

  // Рейтинг MusicMind — звичайне середнє арифметичне балів, які люди бачать у себе (2.8)
  const stats = new Map<string, AlbumStats>();
  for (const a of albums) {
    const s = given.get(a.id) ?? [], v = values.get(a.id) ?? [];
    stats.set(a.id, { avg: v.length ? v.reduce((x, y) => x + y, 0) / v.length : 0, count: s.length, distribution: distribution(s) });
  }

  const trackScores = new Map(data.trackRatings.map((r) => [r.trackId, r.score]));
  const songScores = new Map<string, number[]>();
  for (const r of data.trackRatings) songScores.set(r.albumId, [...(songScores.get(r.albumId) ?? []), r.score]);

  /** Той самий профіль (2.3), порахований за групами жанрів. */
  const familyTaste = (userId: string) => {
    const grouped = new Map([...albumsById].map(([id, a]) => [id, { ...a, tags: familyTags(a.tags) }]));
    const vec = tasteVector(valuesOf(userId), grouped);
    return userId === ME_ID ? withPicked(vec, [], pickedArtists.map((a) => ({ ...a, tags: familyTags(a.tags) }))).vector : vec;
  };

  const taste = (userId: string) => {
    const rs = valuesOf(userId);
    const vec = tasteVector(rs, albumsById);
    const ids = rs.map((r) => r.albumId);
    const shown = userId === ME_ID ? withPicked(vec, [], pickedArtists).vector : vec; // на графіку враховані й вибрані виконавці
    const top = Object.entries(shown).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
    const avg = rs.length ? rs.reduce((a, r) => a + r.score, 0) / rs.length : 0;
    const decades = new Map<number, number>();
    for (const id of ids) {
      const y = albumsById.get(id)?.year;
      if (!y) continue; // рік невідомий
      const d = Math.floor(y / 10) * 10;
      decades.set(d, (decades.get(d) ?? 0) + 1);
    }
    const artistWeight = new Map<string, number>();
    for (const r of rs) {
      const aid = albumsById.get(r.albumId)!.artistId;
      artistWeight.set(aid, (artistWeight.get(aid) ?? 0) + r.score);
    }
    const artistWeights = [...artistWeight.entries()].sort((a, b) => b[1] - a[1]);
    const topArtists = artistWeights.map(([id]) => artistsById.get(id)!);
    return {
      vector: vec,
      topTags: top,
      diversity: diversity(shown),
      mainstream: mainstream(ids, albumsById, minListeners, maxListeners),
      avgScore: avg,
      ratingsCount: rs.length,
      distribution: distribution(ratings.filter((r) => r.userId === userId).map((r) => r.score)),
      decades: [...decades.entries()].sort((a, b) => a[0] - b[0]),
      topArtists,
      artistWeights,
    };
  };

  const pickedArtists = data.favouriteArtists.flatMap((id) => artistsById.get(id) ?? []);
  /** Групи жанрів, які я вибрав; якщо не вибирав — групи вибраних виконавців, а далі альбомів з оцінкою від 3. */
  const ownFamilies = () => {
    const chosen = chosenFamilies(genres);
    if (chosen.length) return chosen;
    const from = pickedArtists.length ? pickedArtists : valuesOf(ME_ID).filter((r) => r.score >= 3).map((r) => albumsById.get(r.albumId)!);
    const n = new Map<string, number>();
    for (const x of from) n.set(genreFamily(x), (n.get(genreFamily(x)) ?? 0) + 1);
    n.delete(OTHER);
    return [...n].sort((a, b) => b[1] - a[1]).map(([family]) => family);
  };
  /** З чого радимо людині; рідкісність жанрів і шкалу популярності рахуємо лише за цими альбомами. */
  const pools = new Map<string, { albums: Album[]; rarity: Record<string, number>; low: number; high: number }>();
  const poolOf = (userId: string) => {
    if (!pools.has(userId)) {
      const own = new Set(userId === ME_ID ? data.advised : []);
      const known = new Set(valuesOf(userId).map((x) => x.albumId));
      const pool = own.size ? albums.filter((a) => own.has(a.id) || known.has(a.id)) : albums;
      const measured = pool.map((a) => a.listeners).filter((x) => x > 0);
      pools.set(userId, { albums: pool, rarity: tagRarity(pool), low: Math.min(...measured, Infinity), high: Math.max(...measured, 0) });
    }
    return pools.get(userId)!;
  };
  const vectors = new Map<string, Record<string, number>>(); // профілі тих, чиї оцінки враховуємо
  const vectorOf = (userId: string) => {
    if (!vectors.has(userId)) vectors.set(userId, positivePart(tasteVector(valuesOf(userId), albumsById)));
    return vectors.get(userId)!;
  };
  /** Голоси інших людей за альбоми, зважені близькістю їхнього смаку. */
  const votesFor = (userId: string, vector: Record<string, number>) => {
    const own = positivePart(vector);
    const near = new Map<string, number>();
    const votes = new Map<string, [number, number][]>();
    for (const r of valued) {
      if (r.userId === userId) continue;
      if (!near.has(r.userId)) near.set(r.userId, Math.max(0, cosine(own, vectorOf(r.userId))));
      votes.set(r.albumId, [...(votes.get(r.albumId) ?? []), [near.get(r.userId)!, r.score]]);
    }
    return votes;
  };
  /** Улюблені артисти людини та ті, кого вона оцінює низько. */
  const favoritesOf = (userId: string) => {
    const own = new Map<string, number[]>();
    for (const r of valuesOf(userId)) {
      const id = albumsById.get(r.albumId)!.artistId;
      own.set(id, [...(own.get(id) ?? []), r.score]);
    }
    const disliked = new Set([...own].filter(([, scores]) => scores.reduce((a, b) => a + b, 0) / scores.length < NEUTRAL).map(([id]) => id));
    const weights = [...own].filter(([id]) => !disliked.has(id)).map(([id, scores]) => [id, favoriteWeight(scores)] as const);
    return { weights: weights.filter(([, w]) => w > 0).sort((a, b) => b[1] - a[1]), disliked, met: own };
  };
  /** `fits` звужує поради ще до правила «не більше двох альбомів артиста»; newOnly — лише незнайомі артисти. */
  const recommendations = (userId: string, fits: (album: Album) => boolean = () => true, newOnly = false) => {
    const mine = favoritesOf(userId);
    const picked = userId === ME_ID ? pickedArtists : [];
    const t = withPicked(tasteVector(valuesOf(userId), albumsById), mine.weights, picked);
    const votes = votesFor(userId, t.vector);
    for (const a of picked) mine.disliked.delete(a.id);
    const rated = new Set(valuesOf(userId).map((r) => r.albumId));
    const favArtists = t.favorites.slice(0, 10);
    const known = new Set(newOnly ? [...mine.met.keys(), ...picked.map((a) => a.id)] : []);
    const pool = poolOf(userId);
    const scored = pool.albums
      .filter((a) => !known.has(a.artistId) && !mine.disliked.has(a.artistId) && fits(a))
      .filter((a) => !rated.has(a.id) && !notInterested.includes(a.id))
      .map((a) => ({ album: a, ...recommendationScore(t.vector, a, favArtists, artistsById, personalRating(votes.get(a.id) ?? [], USUAL), pool.rarity, popularity(a.listeners, pool.low, pool.high)) }))
      .filter((r) => r.genre > 0 || r.sim > 0) // без зв'язку з вашим смаком не радимо
      .map((r) => ({ ...r, reason: r.closest?.id ?? r.tag, why: r.closest ? `схоже на ${r.closest.name}`
        : r.album.listeners > 0 ? `популярне в жанрі ${r.tag}` : `бо вам подобається ${r.tag}` }))
      .sort((a, b) => b.score - a.score || (a.album.id < b.album.id ? -1 : 1));
    return spread(scored);
  };

  const compat = (a: string, b: string) =>
    compatibility(taste(a).vector, taste(b).vector, valuesOf(a), valuesOf(b));

  return {
    me, albums, artists, users, ratings: valued, reviews, globalAvg, following,
    signedIn: data.me !== null,
    reports: data.reports,
    /** Ключі жанрів, які я вибрав. */
    genres,
    /** Чи відомо, що людина любить: вибрала жанри чи виконавців. Доти на головній нічого не радимо. */
    tasteKnown: !data.me || genres.length > 0 || pickedArtists.length > 0,
    /** Виконавці, яких я вибрав сам. */
    favouriteArtists: pickedArtists.map((a) => a.id),
    /** «Хочу послухати», останні збережені спершу. */
    wanted: data.wanted,
    dailyIsPersonal: data.daily?.personal ?? false,
    daily: data.daily ? albumsById.get(data.daily.albumId) : undefined,
    /** Головний альбом для прихованого видання. */
    mainOf: (id: string) => mainOf.get(id),
    stats: (id: string) => stats.get(id)!,
    /** Що я поставив на шкалі; на картках показуємо myValue. */
    myScore: (albumId: string) => ratings.find((r) => r.userId === ME_ID && r.albumId === albumId)?.score,
    /** Мій бал альбому разом з оціненими піснями, формула (2.8). */
    valueOf: (userId: string, albumId: string) => valueBy.get(`${userId}/${albumId}`),
    myValue: (albumId: string) => valueBy.get(`${ME_ID}/${albumId}`),
    trackScore: (trackId: string) => trackScores.get(trackId),
    trackRatingsCount: data.trackRatings.length,
    /** Мої оцінки пісень альбому. */
    songScores: (albumId: string) => songScores.get(albumId) ?? [],
    ratingsOf: valuesOf, taste, familyTaste, ownFamilies, recommendations, compat,
    hasReview: (userId: string, albumId: string) => reviews.some((r) => r.userId === userId && r.albumId === albumId),
    reviewsBy: (userId: string) => reviews.filter((r) => r.userId === userId),
    albumsOf: (artistId: string) => albums.filter((a) => a.artistId === artistId).sort((a, b) => a.year - b.year),
    user: (username: string) => users.find((u) => u.username === username),
    search(q: string) {
      const s = q.trim().toLowerCase();
      if (!s) return { albums: [] as Album[], artists: [] as Artist[], users: [] as User[] };
      return {
        albums: albums.filter((a) => a.title.toLowerCase().includes(s) || a.editions.some((e) => e.title.toLowerCase().includes(s)) || artistOf(a).name.toLowerCase().includes(s) || a.tags.some((t) => t.tag.includes(s))),
        artists: artists.filter((a) => a.name.toLowerCase().includes(s)),
        users: users.filter((u) => u.username.includes(s) || u.displayName.toLowerCase().includes(s)),
      };
    },
    chart(opts: { genre?: string; decade?: number }) {
      return albums
        .filter((a) => !opts.genre || hasTag(a, opts.genre))
        .filter((a) => !opts.decade || Math.floor(a.year / 10) * 10 === opts.decade)
        .map((a) => ({ album: a, stats: stats.get(a.id)! }))
        .sort((a, b) => Number(b.stats.count > 0) - Number(a.stats.count > 0) || b.stats.avg - a.stats.avg || b.stats.count - a.stats.count);
    },
    feed(userId: string) {
      const follows = userId === ME_ID ? following : [];
      const items = [
        ...reviews.filter((r) => follows.includes(r.userId)).map((r) => ({ kind: "review" as const, userId: r.userId, albumId: r.albumId, score: valueBy.get(`${r.userId}/${r.albumId}`) ?? 0, date: r.date })),
        ...valued.filter((r) => follows.includes(r.userId)).map((r) => ({ kind: "rating" as const, userId: r.userId, albumId: r.albumId, score: r.score, date: r.date })),
      ];
      return items.sort((a, b) => b.date.localeCompare(a.date)).slice(0, 8);
    },
  };
}

export type Db = ReturnType<typeof buildDb>;

export function useDb(): Db {
  const data = useApp((s) => s.data)!;
  const notInterested = useApp((s) => s.notInterested);
  return useMemo(() => buildDb(data, notInterested), [data, notInterested]);
}

export const allTags = (albums: Album[]) =>
  [...new Set(albums.flatMap((a) => a.tags.map((t) => t.tag).filter((t) => hasTag(a, t))))].sort();
