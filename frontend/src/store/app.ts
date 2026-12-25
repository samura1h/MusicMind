// Стан застосунку: знімок даних з бекенду + дії, що викликають REST API.
// У localStorage лишаються тільки особисті позначки, для яких немає таблиць у БД.

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api, ApiError, refreshSession, setToken } from "@/api/client";
import type { Snapshot } from "@/api/types";

/** Особисті позначки одного акаунта. */
type Marks = Pick<AppState, "wantToListen" | "notInterested" | "skipped" | "round">;

/** Скільки альбомів оцінюємо за один підхід на головній. */
export const ROUND_SIZE = 10;

interface AppState {
  /** Чиї позначки зараз відкриті та позначки інших акаунтів цього браузера. */
  owner: string | null;
  marks: Record<string, Marks>;
  data: Snapshot | null;
  loadError: string;
  wantToListen: string[];
  notInterested: string[];
  /** Альбоми, пропущені в блоці «оцініть» на головній. */
  skipped: string[];
  /** Альбоми, оцінені в поточному підході на головній. */
  round: string[];
  /** Повідомлення про невдалу дію; показує його AppShell. */
  problem: string;

  load: () => Promise<void>;
  reload: () => Promise<void>;
  authenticate: (mode: "login" | "register", body: Record<string, unknown>) => Promise<void>;
  signOut: () => Promise<void>;
  setScore: (albumId: string, score: number | null) => Promise<boolean>;
  setTrackScore: (trackId: string, score: number | null) => Promise<boolean>;
  saveReview: (albumId: string, body: string, reviewId?: string) => Promise<boolean>;
  removeReview: (reviewId: string) => Promise<boolean>;
  toggleLike: (reviewId: string) => Promise<boolean>;
  report: (reviewId: string, reason: string) => Promise<boolean>;
  toggleFollow: (username: string) => Promise<boolean>;
  run: (action: () => Promise<unknown>) => Promise<boolean>;
  toggleWant: (albumId: string) => void;
  dismiss: (albumId: string) => void;
  restoreDismissed: () => void;
  skip: (albumId: string) => void;
  restoreSkipped: () => void;
  addToRound: (albumId: string) => void;
  newRound: () => void;
}

const toggle = (list: string[], id: string) =>
  list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

const NO_MARKS: Marks = { wantToListen: [], notInterested: [], skipped: [], round: [] };

/** Кожен акаунт у цьому браузері має власні позначки. */
function switchOwner(s: AppState, id: string): Partial<AppState> {
  if (s.owner === id) return {};
  if (s.owner === null) return id ? { owner: id } : {}; // позначки, збережені до поділу за акаунтами
  const { wantToListen, notInterested, skipped, round } = s;
  return { owner: id, marks: { ...s.marks, [s.owner]: { wantToListen, notInterested, skipped, round } }, ...NO_MARKS, ...s.marks[id] };
}

export const useApp = create<AppState>()(
  persist(
    (set, get) => ({
      data: null,
      owner: null,
      marks: {},
      loadError: "",
      problem: "",
      wantToListen: [],
      notInterested: [],
      skipped: [],
      round: [],

      load: async () => {
        await refreshSession();
        await get().reload();
      },
      reload: async () => {
        try {
          const data = await api<Snapshot>("/snapshot");
          set((s) => ({ data, loadError: "", ...switchOwner(s, data.me?.id ?? "") }));
        } catch (e) {
          set({ loadError: e instanceof ApiError ? e.message : "Не вдалося з'єднатися з сервером." });
        }
      },
      authenticate: async (mode, body) => {
        const session = await api<{ access_token: string }>(`/auth/${mode}`, "POST", body);
        setToken(session.access_token);
        await get().reload();
      },
      signOut: async () => {
        await api("/auth/logout", "POST");
        setToken(null);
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
      toggleWant: (id) => set((s) => ({ wantToListen: toggle(s.wantToListen, id) })),
      dismiss: (id) => set((s) => ({ notInterested: [...s.notInterested, id] })),
      restoreDismissed: () => set({ notInterested: [] }),
      // Пропущений альбом теж займає місце в підході
      skip: (id) => set((s) => ({ skipped: [...s.skipped.filter((x) => x !== id), id], round: s.round.includes(id) ? s.round : [...s.round, id] })),
      restoreSkipped: () => set({ skipped: [] }),
      addToRound: (id) => set((s) => (s.round.includes(id) ? {} : { round: [...s.round, id] })),
      newRound: () => set({ round: [] }),
    }),
    { name: "musicmind", partialize: (s) => ({ owner: s.owner, marks: s.marks, wantToListen: s.wantToListen, notInterested: s.notInterested, skipped: s.skipped, round: s.round }) },
  ),
);
