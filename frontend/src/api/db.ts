// Шар даних: перетворює знімок з бекенду на зручні для сторінок вибірки.
// Формули в lib/model.ts ті самі, що в backend/app/services/math_model.py.

import { useMemo } from "react";
import { useApp } from "@/store/app";
import type { Album, AlbumStats, Artist, Snapshot, User } from "./types";
import {
  compatibility, distribution, diversity, mainstream, recommendationScore, tagRarity, tasteVector, weightedRating,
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
  const listeners = albums.map((a) => a.lastfmListeners).filter((x) => x > 0);
  const minListeners = Math.min(...listeners, Infinity);
  const maxListeners = Math.max(...listeners, 0);

  // У формулах і на картках — бал з урахуванням пісень (2.8); у розподілі й на шкалі — те, що людина поставила
  const valued = ratings.map((r) => ({ ...r, score: r.value ?? r.score }));
  const valueBy = new Map(valued.map((r) => [`${r.userId}/${r.albumId}`, r.score]));
  const { reviews } = data;
  const mainOf = new Map(albums.flatMap((a) => a.editions.map((e) => [e.id, a.id] as const)));
  const valuesOf = (userId: string) => valued.filter((r) => r.userId === userId);
  const byAlbum = new Map<string, number[]>();
  for (const r of valued) byAlbum.set(r.albumId, [...(byAlbum.get(r.albumId) ?? []), r.score]);
  const given = new Map<string, number[]>();
  for (const r of ratings) given.set(r.albumId, [...(given.get(r.albumId) ?? []), r.score]);
  const all = valued.map((r) => r.score);
  const globalAvg = all.length ? all.reduce((a, b) => a + b, 0) / all.length : 0;

  const stats = new Map<string, AlbumStats>();
  for (const a of albums) {
    const s = byAlbum.get(a.id) ?? [];
    const avg = s.length ? s.reduce((x, y) => x + y, 0) / s.length : 0;
    stats.set(a.id, { avg, count: s.length, weighted: weightedRating(avg, s.length, globalAvg), shown: s.length ? weightedRating(avg, s.length, globalAvg) : 0, distribution: distribution(given.get(a.id) ?? []) });
  }

  const trackScores = new Map(data.trackRatings.map((r) => [r.trackId, r.score]));
  const songScores = new Map<string, number[]>();
  for (const r of data.trackRatings) songScores.set(r.albumId, [...(songScores.get(r.albumId) ?? []), r.score]);
  const listensOf = (userId: string) => data.listens.filter((l) => l.userId === userId && albumsById.has(l.albumId));

  const taste = (userId: string) => {
    const rs = valuesOf(userId);
    const ls = listensOf(userId);
    const vec = tasteVector(rs, ls, albumsById);
    const ids = [...new Set([...rs.map((r) => r.albumId), ...ls.map((l) => l.albumId)])];
    const top = Object.entries(vec).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
    const avg = rs.length ? rs.reduce((a, r) => a + r.score, 0) / rs.length : 0;
    const decades = new Map<number, number>();
    for (const id of ids) {
      const y = albumsById.get(id)?.year;
      if (!y) continue; // рік невідомий
      const d = Math.floor(y / 10) * 10;
      decades.set(d, (decades.get(d) ?? 0) + 1);
    }
    const playsByArtist = new Map<string, number>();
    for (const l of ls) {
      const aid = albumsById.get(l.albumId)!.artistId;
      playsByArtist.set(aid, (playsByArtist.get(aid) ?? 0) + l.plays);
    }
    const artistWeight = new Map<string, number>();
    for (const r of rs) {
      const aid = albumsById.get(r.albumId)!.artistId;
      artistWeight.set(aid, (artistWeight.get(aid) ?? 0) + r.score);
    }
    for (const l of ls) {
      const aid = albumsById.get(l.albumId)!.artistId;
      artistWeight.set(aid, (artistWeight.get(aid) ?? 0) + Math.log(1 + l.plays));
    }
    const artistWeights = [...artistWeight.entries()].sort((a, b) => b[1] - a[1]);
    const topArtists = artistWeights.map(([id]) => artistsById.get(id)!);
    return {
      vector: vec,
      topTags: top,
      diversity: diversity(vec),
      mainstream: mainstream(ids, albumsById, minListeners, maxListeners),
      avgScore: avg,
      ratingsCount: rs.length,
      distribution: distribution(ratings.filter((r) => r.userId === userId).map((r) => r.score)),
      decades: [...decades.entries()].sort((a, b) => a[0] - b[0]),
      topArtists,
      artistWeights,
      artistPlays: [...playsByArtist].sort((a, b) => b[1] - a[1]).slice(0, 10).map(([id, n]) => [artistsById.get(id)!.name, n] as const),
      totalPlays: ls.reduce((a, l) => a + l.plays, 0),
    };
  };

  const rarity = tagRarity(albums);
  /** `fits` звужує поради ще до правила «не більше двох альбомів артиста»; newOnly — лише незнайомі артисти. */
  const recommendations = (userId: string, fits: (album: Album) => boolean = () => true, newOnly = false) => {
    const t = taste(userId);
    const rated = new Set(valuesOf(userId).map((r) => r.albumId));
    const listened = new Set(listensOf(userId).map((l) => l.albumId));
    const favArtists = t.artistWeights.slice(0, 10);
    const known = new Set(newOnly ? t.artistWeights.map(([id]) => id) : []);
    const scored = albums
      .filter((a) => !known.has(a.artistId) && fits(a))
      .filter((a) => !rated.has(a.id) && !listened.has(a.id) && !notInterested.includes(a.id))
      .map((a) => ({ album: a, ...recommendationScore(t.vector, a, favArtists, artistsById, stats.get(a.id)!.weighted, rarity), listened: listened.has(a.id) }))
      .filter((r) => r.genre > 0 || r.sim > 0) // без зв'язку з вашим смаком не радимо
      .sort((a, b) => b.score - a.score);
    // Не більше двох альбомів одного артиста у видачі
    const perArtist = new Map<string, number>();
    return scored.filter((r) => {
      const n = perArtist.get(r.album.artistId) ?? 0;
      perArtist.set(r.album.artistId, n + 1);
      return n < 2;
    }).map((r) => {
      const why = r.sim > 0.3 && r.closest
        ? `схоже на ${r.closest.name}`
        : `бо ви слухаєте ${[...r.album.tags].sort((x, y) => (t.vector[y.tag] ?? 0) * y.weight - (t.vector[x.tag] ?? 0) * x.weight)[0]?.tag ?? "схожу музику"}`;
      return { ...r, why };
    });
  };

  const compat = (a: string, b: string) =>
    compatibility(taste(a).vector, taste(b).vector, valuesOf(a), valuesOf(b));

  return {
    me, albums, artists, users, ratings: valued, reviews, globalAvg, following,
    signedIn: data.me !== null,
    lists: data.lists,
    reports: data.reports,
    integrations: data.integrations,
    weekly: data.weekly ? albumsById.get(data.weekly.albumId) : undefined,
    /** Головний альбом для прихованого видання. */
    mainOf: (id: string) => mainOf.get(id),
    stats: (id: string) => stats.get(id)!,
    /** Що я поставив на шкалі; на картках показуємо myValue. */
    myScore: (albumId: string) => ratings.find((r) => r.userId === ME_ID && r.albumId === albumId)?.score,
    /** Мій бал альбому разом з оціненими піснями, формула (2.8). */
    valueOf: (userId: string, albumId: string) => valueBy.get(`${userId}/${albumId}`),
    myValue: (albumId: string) => valueBy.get(`${ME_ID}/${albumId}`),
    trackScore: (trackId: string) => trackScores.get(trackId),
    /** Мої оцінки пісень альбому. */
    songScores: (albumId: string) => songScores.get(albumId) ?? [],
    ratingsOf: valuesOf, listensOf, taste, recommendations, compat,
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
        .filter((a) => !opts.genre || a.tags.some((t) => t.tag === opts.genre && t.weight >= 50))
        .filter((a) => !opts.decade || Math.floor(a.year / 10) * 10 === opts.decade)
        .map((a) => ({ album: a, stats: stats.get(a.id)! }))
        .sort((a, b) => Number(b.stats.count > 0) - Number(a.stats.count > 0) || b.stats.weighted - a.stats.weighted);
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
  [...new Set(albums.flatMap((a) => a.tags.filter((t) => t.weight >= 50).map((t) => t.tag)))].sort();
