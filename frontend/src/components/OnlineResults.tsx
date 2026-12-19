import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { useToast } from "@/components/ui";

interface AlbumHit { id: string; title: string; artist: string; coverUrl: string; year: string | null; genre: string | null }
interface SongHit extends AlbumHit { albumId: string; album: string }
interface ArtistHit { id: string; name: string; genre: string | null }
interface Found { artists: ArtistHit[]; songs: SongHit[]; albums: AlbumHit[] }

/** Усе, чого ще немає в каталозі: шукаємо в Apple Music і додаємо тоді, коли відкривають. */
export function OnlineResults({ q }: { q: string }) {
  const [state, setState] = useState<{ q: string; found: Found | null; error: string }>({ q: "", found: null, error: "" });
  const [busy, setBusy] = useState("");
  const reload = useApp((s) => s.reload);
  const signedIn = useDb().signedIn;
  const navigate = useNavigate();
  const toast = useToast();

  useEffect(() => {
    if (q.trim().length < 2) return;
    let active = true;
    const timer = setTimeout(() => {
      api<Found>(`/search/online?q=${encodeURIComponent(q.trim())}`)
        .then((found) => active && setState({ q, found, error: "" }))
        .catch((e: Error) => active && setState({ q, found: null, error: e.message }));
    }, 500);
    return () => { active = false; clearTimeout(timer); };
  }, [q]);

  if (q.trim().length < 2) return null;
  if (state.q !== q) return <p role="status" className="mt-10 text-sm text-ink-3">Шукаємо в Apple Music…</p>;
  if (!state.found) return <p className="mt-10 text-sm text-warning">{state.error}</p>;
  const { artists, songs, albums } = state.found;

  // Додає знайдене в каталог і відкриває його сторінку
  const open = async (key: string, page: "album" | "artist", path: string, body: object) => {
    if (!signedIn) {
      toast("Увійдіть, щоб відкривати нову музику");
      return navigate("/login");
    }
    setBusy(key);
    try {
      const { id } = await api<{ id: string }>(path, "POST", body);
      await reload();
      navigate(`/${page}/${id}`);
    } catch (e) {
      toast((e as Error).message);
      setBusy("");
    }
  };
  const openAlbum = (key: string, id: string) => open(key, "album", "/catalog/import", { source: "apple", id, country: "ua" });

  const row = (key: string, cover: string | null, title: string, sub: string, onOpen: () => void) => (
    <li key={key}>
      <button type="button" disabled={busy !== ""} onClick={onOpen} className="flex w-full items-center gap-3 rounded-[var(--radius-sm)] px-1 py-2.5 text-left hover:bg-raised disabled:opacity-60">
        {cover && <img src={cover} alt="" loading="lazy" className="h-12 w-12 shrink-0 rounded-[var(--radius-xs)] object-cover" />}
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{title}</span>
          <span className="block truncate text-sm text-ink-2">{sub}</span>
        </span>
        <span className="shrink-0 text-sm text-ink-3">{busy === key ? "Завантажуємо…" : "Відкрити"}</span>
      </button>
    </li>
  );
  const group = (title: string, items: ReactNode[]) => items.length > 0 && (
    <section aria-label={title} className="mt-10">
      <h2 className="mb-2 text-xl font-semibold">{title}</h2>
      <ul className="divide-y divide-line">{items}</ul>
    </section>
  );

  return (
    <>
      {group("Гурти й виконавці", artists.map((a) => row(`artist-${a.id}`, null, a.name, a.genre ?? "Виконавець",
        () => open(`artist-${a.id}`, "artist", "/catalog/import-artist", { id: a.id, name: a.name, country: "ua" }))))}
      {group("Пісні", songs.map((s) => row(`song-${s.id}`, s.coverUrl, s.title, [s.artist, s.album, s.genre].filter(Boolean).join(" · "),
        () => openAlbum(`song-${s.id}`, s.albumId))))}
      {group("Альбоми з Apple Music", albums.map((a) => row(`album-${a.id}`, a.coverUrl, a.title, [a.artist, a.year, a.genre].filter(Boolean).join(" · "),
        () => openAlbum(`album-${a.id}`, a.id))))}
      {!artists.length && !songs.length && !albums.length && <p className="mt-10 text-sm text-ink-3">В Apple Music теж нічого не знайдено.</p>}
    </>
  );
}
