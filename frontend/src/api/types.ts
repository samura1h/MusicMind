// Типи відповідають схемі БД з розділу 4 ARCHITECTURE.md і відповідям бекенду.

export type ID = string;

export interface Artist {
  id: ID;
  mbid?: string;
  name: string;
  country?: string;
  type: "person" | "group";
  beginYear?: number;
  tags: TagWeight[];
  similar: { artistId: ID; match: number }[];
  lastfmListeners: number;
}

export interface TagWeight {
  tag: string;
  weight: number; // 0–100, як у album.getTopTags Last.fm
}

export interface Track {
  position: number;
  title: string;
}

export interface Album {
  id: ID;
  mbid?: string;
  title: string;
  artistId: ID;
  year: number;
  primaryType: "album" | "ep" | "single";
  spotifyId?: string | null;
  coverUrl?: string; // з Cover Art Archive; поки немає — генерується обкладинка-заглушка
  palette: [string, string, string]; // кольори для обкладинки-заглушки і підсвітки сторінки
  pattern: "rings" | "bands" | "grid" | "bloom" | "split";
  tags: TagWeight[];
  tracks: Track[];
  lastfmListeners: number;
}

export interface User {
  id: ID;
  username: string;
  displayName: string;
  bio?: string;
  role: "user" | "moderator" | "admin";
  joined: string;
  hue: number; // колір аватара-заглушки
  lastfmUsername?: string;
  favorites: ID[]; // топ-4 альбоми профілю
  blocked?: boolean;
}

export interface Rating {
  id: ID;
  userId: ID;
  albumId: ID;
  score: number; // 0.5–5.0, крок 0.5
  date: string;
}

export interface Review {
  id: ID;
  userId: ID;
  albumId: ID;
  score: number;
  title?: string;
  body: string;
  likes: number;
  date: string;
  hidden?: boolean;
}

export interface MusicList {
  id: ID;
  userId: ID;
  title: string;
  description?: string;
  ranked: boolean;
  items: { albumId: ID; note?: string }[];
}

export interface Listen {
  userId: ID;
  albumId: ID;
  plays: number;
}

export interface Report {
  id: ID;
  reviewId: ID;
  reporterId: ID;
  reason: string;
  status: "open" | "resolved" | "rejected";
  date: string;
}

export interface AlbumStats {
  avg: number;
  count: number;
  weighted: number;
  /** What the UI shows: 0 until the album has at least one rating. */
  shown: number;
  distribution: number[]; // 10 кошиків: 0.5, 1.0 … 5.0
}

export interface Integration {
  enabled: boolean;
  connected?: boolean;
  username?: string;
  lastSync?: string | null;
}

/** Відповідь GET /api/v1/snapshot. */
export interface Snapshot {
  me: (User & { email: string }) | null;
  albums: Album[];
  artists: Artist[];
  users: User[];
  ratings: Rating[];
  reviews: Review[];
  lists: MusicList[];
  listens: Listen[];
  reports: Report[];
  following: ID[];
  likedReviews: ID[];
  integrations: { lastfm: Integration; spotify: Integration };
}
