// Стан застосунку: знімок даних з бекенду + дії, що викликають REST API.
// У localStorage лишаються тільки особисті позначки, для яких немає таблиць у БД.

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api, ApiError, refreshSession, setToken } from "@/api/client";
import { roundNow } from "@/lib/rounds";
import type { AlbumDetails, Snapshot } from "@/api/types";

/** Особисті позначки одного акаунта. */
type Marks = Pick<AppState, "wantToListen" | "notInterested" | "skipped" | "round" | "roundNo">;

/** Скільки альбомів оцінюємо за один підхід на головній. */
export const ROUND_SIZE = 10;

interface AppState {
  /** Чиї позначки зараз відкриті та позначки інших акаунтів цього браузера. */
  owner: string | null;
  marks: Record<string, Marks>;
  data: Snapshot | null;
  loadError: string;
  /** Пісні, рецензії й історія оцінки відкритих альбомів; null — не вдалося завантажити. */
  details: Record<string, AlbumDetails | null>;
  unread: number;
  /** Список «Хочу послухати» старих версій сайту: після входу переходить на сервер. */
  wantToListen: string[];
  notInterested: string[];
  /** Альбоми, пропущені в блоці «оцініть» на головній. */
  skipped: string[];
  /** Альбоми, оцінені в поточному підході на головній. */
  round: string[];
  /** Номер підбору, до якого належить round. */
  roundNo: number;
  /** Повідомлення про невдалу дію; показує його AppShell. */
  problem: string;

  load: () => Promise<void>;
  reload: () => Promise<void>;
  loadDetails: (albumId: string) => Promise<void>;
  /** Альбом на екрані: деталі завантажуються й оновлюються, доки його не закриють. */
  watchDetails: (albumId: string) => () => void;
  checkNotifications: () => Promise<void>;
  authenticate: (mode: "login" | "register" | "reset", body: Record<string, unknown>) => Promise<void>;
  signOut: () => Promise<void>;
  deleteAccount: (password: string) => Promise<void>;
  setScore: (albumId: string, score: number | null) => Promise<boolean>;
  setTrackScore: (trackId: string, score: number | null) => Promise<boolean>;
  saveReview: (albumId: string, body: string, reviewId?: string) => Promise<boolean>;
  removeReview: (reviewId: string) => Promise<boolean>;
  toggleLike: (reviewId: string) => Promise<boolean>;
  report: (reviewId: string, reason: string) => Promise<boolean>;
  toggleFollow: (username: string) => Promise<boolean>;
  run: (action: () => Promise<unknown>) => Promise<boolean>;
  toggleWant: (albumId: string) => Promise<boolean>;
  dismiss: (albumId: string) => void;
  restoreDismissed: () => void;
  skip: (albumId: string) => void;
  restoreSkipped: () => void;
  addToRound: (albumId: string) => void;
  /** Кожні 4 години підхід починається спочатку; true — щойно почався новий. */
  syncRound: () => boolean;
}

const NO_MARKS: Marks = { wantToListen: [], notInterested: [], skipped: [], round: [], roundNo: 0 };

const onScreen = new Map<string, number>();
let requests = 0;
let wanting: Promise<unknown> = Promise.resolve(); // швидкі натискання виконуються по черзі
const latest = new Map<string, number>(); // повільна стара відповідь не має перекрити нову

/** Позначки, поставлені виданню до об'єднання, переходять до головного альбому. */
function toMain(s: Marks, data: Snapshot): Marks {
  const main = new Map(data.albums.flatMap((a) => a.editions.map((e) => [e.id, a.id] as const)));
  const move = (ids: string[]) => (ids.some((id) => main.has(id)) ? [...new Set(ids.map((id) => main.get(id) ?? id))] : ids);
  return { wantToListen: move(s.wantToListen), notInterested: move(s.notInterested), skipped: move(s.skipped), round: move(s.round), roundNo: s.roundNo };
}

/** Кожен акаунт у цьому браузері має власні позначки. */
function switchOwner(s: AppState, id: string): Partial<AppState> {
  if (s.owner === id) return {};
  if (s.owner === null) return id ? { owner: id } : {}; // позначки, збережені до поділу за акаунтами
  const { wantToListen, notInterested, skipped, round, roundNo } = s;
  return { owner: id, marks: { ...s.marks, [s.owner]: { wantToListen, notInterested, skipped, round, roundNo } }, ...NO_MARKS, ...s.marks[id] };
}

export const useApp = create<AppState>()(
  persist(
    (set, get) => ({
      data: null,
      owner: null,
      marks: {},
      loadError: "",
      details: {},
      unread: 0,
      problem: "",
      wantToListen: [],
      notInterested: [],
      skipped: [],
      round: [],
      roundNo: 0,

      load: async () => {
        await refreshSession();
        await get().reload();
      },
      reload: async () => {
        try {
          const [data] = await Promise.all([api<Snapshot>("/snapshot"), ...[...onScreen.keys()].map(get().loadDetails)]);
          set((s) => {
            const owner = switchOwner(s, data.me?.id ?? "");
            return { data, loadError: "", ...owner, ...toMain({ ...s, ...owner }, data) };
          });
          const old = get().wantToListen;
          if (data.me && old.length) {
            // не вийшло — список лишається в браузері до наступного разу
            const moved = await api<{ albums: string[] }>("/users/me/wanted", "POST", { albums: old.slice(-1000) }).catch(() => null);
            if (moved) set((s) => (s.data?.me?.id === data.me!.id ? { wantToListen: [], data: { ...s.data, wanted: moved.albums } } : {}));
          }
        } catch (e) {
          set({ loadError: e instanceof ApiError ? e.message : "Не вдалося з'єднатися з сервером." });
        }
      },
      loadDetails: async (albumId) => {
        const request = ++requests;
        latest.set(albumId, request);
        const details = await api<AlbumDetails>(`/albums/${albumId}/details`).catch(() => get().details[albumId] ?? null);
        if (latest.get(albumId) === request) set((s) => ({ details: { ...s.details, [albumId]: details } }));
      },
      watchDetails: (albumId) => {
        const n = onScreen.get(albumId) ?? 0;
        onScreen.set(albumId, n + 1);
        if (n === 0) void get().loadDetails(albumId);
        return () => {
          const left = onScreen.get(albumId)! - 1;
          if (left) onScreen.set(albumId, left);
          else onScreen.delete(albumId);
        };
      },
      checkNotifications: async () => {
        if (!get().data?.me) { set({ unread: 0 }); return; }
        const answer = await api<{ unread: number }>("/notifications").catch(() => null);
        if (answer) set({ unread: answer.unread });
      },
      authenticate: async (mode, body) => {
        const session = await api<{ access_token: string }>(`/auth/${mode}`, "POST", body);
        setToken(session.access_token);
        set({ details: {} });
        await get().reload();
      },
      signOut: async () => {
        await api("/auth/logout", "POST");
        setToken(null);
        set({ details: {}, unread: 0 });
        await get().reload();
      },
      deleteAccount: async (password) => {
        await api("/users/me", "DELETE", { password });
        setToken(null);
        const { [get().owner ?? ""]: _, ...marks } = get().marks;
        set({ details: {}, unread: 0, owner: null, marks, ...NO_MARKS });
        await get().reload();
      },
      // Усі зміни: запит -> оновити знімок. Гостя відправляємо на сторінку входу.
      run: async (action) => {
        if (!get().data?.me) {
          window.location.assign("/login");
          return false;
        }
        try {
          await action();
          await get().reload();
          set({ problem: "" });
          return true;
        } catch (e) {
          set({ problem: e instanceof Error ? e.message : "Щось пішло не так" });
          return false;
        }
      },
      setScore: (albumId, score) => get().run(async () => {
        if (score) return api("/ratings", "PUT", { target_type: "album", target_id: albumId, score });
        const { data } = get();
        const mine = data?.ratings.find((r) => r.albumId === albumId && r.userId === data.me?.id);
        if (mine) await api(`/ratings/${mine.id}`, "DELETE");
      }),
      setTrackScore: (trackId, score) => get().run(async () => {
        if (score) return api("/ratings", "PUT", { target_type: "track", target_id: trackId, score });
        const mine = get().data?.trackRatings.find((r) => r.trackId === trackId);
        if (mine) await api(`/ratings/${mine.id}`, "DELETE");
      }),
      saveReview: (albumId, body, reviewId) => get().run(() =>
        reviewId ? api(`/reviews/${reviewId}`, "PATCH", { body }) : api("/reviews", "POST", { album_id: albumId, body })),
      removeReview: (id) => get().run(() => api(`/reviews/${id}`, "DELETE")),
      toggleLike: (id) => get().run(() => api(`/reviews/${id}/like`, "POST")),
      report: (id, reason) => get().run(() => api(`/reviews/${id}/report`, "POST", { reason })),
      toggleFollow: (username) => get().run(() => {
        const { data } = get();
        const user = data!.users.find((u) => u.username === username)!;
        return api(`/users/${username}/follow`, data!.following.includes(user.id) ? "DELETE" : "POST");
      }),
      toggleWant: (id) => {
        const { data } = get();
        const saved = data?.wanted.includes(id);
        // кнопка змінюється одразу, не чекаючи сервера
        if (data?.me) set({ data: { ...data, wanted: saved ? data.wanted.filter((x) => x !== id) : [id, ...data.wanted] } });
        const done = wanting.then(() => get().run(() => api(`/users/me/wanted/${id}`, saved ? "DELETE" : "PUT")));
        wanting = done;
        return done.then((ok) => {
          if (!ok && data?.me) void get().reload(); // повертаємо те, що є на сервері
          return ok;
        });
      },
      dismiss: (id) => set((s) => ({ notInterested: [...s.notInterested, id] })),
      restoreDismissed: () => set({ notInterested: [] }),
      // Пропущений альбом теж займає місце в підході
      skip: (id) => set((s) => ({ skipped: [...s.skipped.filter((x) => x !== id), id], round: s.round.includes(id) ? s.round : [...s.round, id] })),
      restoreSkipped: () => set({ skipped: [] }),
      addToRound: (id) => set((s) => (s.round.includes(id) ? {} : { round: [...s.round, id] })),
      syncRound: () => {
        const roundNo = roundNow();
        if (get().roundNo === roundNo) return false;
        set({ round: [], roundNo });
        return true;
      },
    }),
    { name: "musicmind", partialize: (s) => ({ owner: s.owner, marks: s.marks, wantToListen: s.wantToListen, notInterested: s.notInterested, skipped: s.skipped, round: s.round, roundNo: s.roundNo }) },
  ),
);
