import { Link } from "react-router-dom";
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Download, Pencil, Plus, X } from "lucide-react";
import { api } from "@/api/client";
import { albumsById, artistOf, useDb } from "@/api/db";
import type { Album, Song, User } from "@/api/types";
import { CARD_HEIGHT, CARD_WIDTH, drawTopCard, type CardData } from "@/lib/topCard";
import { useApp } from "@/store/app";
import { Button, Input, useToast } from "./ui";
import { score as fmt } from "@/lib/format";

const LIMIT = 5;
interface Online { songs: (Song & { album: string })[]; albums: { id: string; title: string; artist: string; coverUrl: string | null }[] }
interface Row { key: string; title: string; artist: string; coverUrl: string | null; score?: number }

const albumRow = (a: Album): Row => ({ key: a.id, title: a.title, artist: artistOf(a).name, coverUrl: a.coverUrl ?? null });
const songRow = (s: Song): Row => ({ key: s.id, title: s.title, artist: s.artist, coverUrl: s.coverUrl });

/** Топ 5 альбомів і пісень у профілі: картка, яку можна зберегти як фото, і редактор для власника. */
export function TopCard({ user, isMe }: { user: User; isMe: boolean }) {
  const [editing, setEditing] = useState(false);
  const albums = (user.top?.albums ?? []).flatMap((id) => albumsById.get(id) ?? []);
  const songs = user.top?.songs ?? [];
  const empty = !albums.length && !songs.length;
  if (empty && !isMe) return null;

  return (
    <section aria-labelledby="top5" className="mt-10">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="top5" className="text-xl font-semibold">Топ 5</h2>
        {isMe && !editing && !empty && <Button size="sm" onClick={() => setEditing(true)}><Pencil size={15} aria-hidden="true" /> Змінити</Button>}
      </div>
      {editing ? (
        <Editor albums={albums} songs={songs} onClose={() => setEditing(false)} />
      ) : empty ? (
        <div className="rounded-[var(--radius-lg)] border border-line bg-surface p-6">
          <p className="max-w-[60ch] text-ink-2">Виберіть 5 улюблених альбомів і 5 пісень. З їхніх обкладинок складеться ваша платівка, яку можна зберегти як фото.</p>
          <Button variant="primary" className="mt-4" onClick={() => setEditing(true)}><Plus size={17} aria-hidden="true" /> Скласти топ 5</Button>
        </div>
      ) : (
        <Card user={user} albums={albums} songs={songs} />
      )}
    </section>
  );
}

function Card({ user, albums, songs }: { user: User; albums: Album[]; songs: Song[] }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawn, setDrawn] = useState("");
  const toast = useToast();
  // Рядок, а не об'єкт: знімок даних оновлюється часто, а перемальовувати варто лише нову картку
  const source = JSON.stringify({
    name: user.displayName, username: user.username, avatarUrl: user.avatarUrl,
    albums: albums.map((a) => ({ title: a.title, artist: artistOf(a).name, coverUrl: a.coverUrl ?? null, color: a.palette[1] })),
    songs: songs.map((s) => ({ title: s.title, artist: s.artist, coverUrl: s.coverUrl, color: "#4B433F" })),
  } satisfies CardData);

  useEffect(() => {
    let active = true;
    drawTopCard(canvas.current!, JSON.parse(source) as CardData, () => !active).then(
      () => { if (active) setDrawn(source); },
      () => { if (active) toast("Не вдалося намалювати картку"); },
    );
    return () => { active = false; };
  }, [source, toast]);

  const save = () => canvas.current!.toBlob((blob) => {
    if (!blob) return toast("Не вдалося зберегти фото");
    const url = URL.createObjectURL(blob);
    Object.assign(document.createElement("a"), { href: url, download: `musicmind-top5-${user.username}.png` }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "image/png");

  const ready = drawn === source;
  const label = [
    albums.length && `Альбоми: ${albums.map((a, i) => `${i + 1}. ${a.title}, ${artistOf(a).name}`).join("; ")}`,
    songs.length && `Пісні: ${songs.map((s, i) => `${i + 1}. ${s.title}, ${s.artist}`).join("; ")}`,
  ].filter(Boolean).join(". ");
  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[400px_1fr] lg:gap-12">
    <div className="w-full max-w-[400px]">
      <canvas ref={canvas} width={CARD_WIDTH} height={CARD_HEIGHT} role="img" aria-label={`Топ 5, ${user.displayName}. ${label}`} aria-busy={!ready}
        className={`block h-auto w-full rounded-[var(--radius-lg)] bg-surface transition-opacity duration-200 ${ready ? "" : "opacity-40"}`} />
      <Button variant="primary" className="mt-4 w-full" disabled={!ready} onClick={save}><Download size={17} aria-hidden="true" /> {ready ? "Зберегти фото" : "Малюємо картку…"}</Button>
    </div>
    {/* На телефоні досить самої картки */}
    <div className="hidden space-y-8 lg:block">
      {albums.length > 0 && <Side title="Альбоми" rows={albums.map((a) => ({ ...albumRow(a), to: `/album/${a.id}` }))} />}
      {songs.length > 0 && <Side title="Пісні" rows={songs.map(songRow)} />}
    </div>
    </div>
  );
}

function Side({ title, rows }: { title: string; rows: (Row & { to?: string })[] }) {
  return (
    <section aria-label={title}>
      <h3 className="mb-2 font-semibold">{title}</h3>
      <ol className="divide-y divide-line">
        {rows.map((r, i) => (
          <li key={r.key} className="flex items-center gap-4 py-2.5">
            <span className="num w-4 shrink-0 text-center font-semibold text-ink-3">{i + 1}</span>
            <Thumb url={r.coverUrl} />
            <div className="min-w-0 text-sm">
              {r.to ? <Link to={r.to} className="block truncate font-medium hover:text-accent">{r.title}</Link> : <p className="truncate font-medium">{r.title}</p>}
              <p className="truncate text-ink-3">{r.artist}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Thumb({ url }: { url: string | null }) {
  return <div className="h-10 w-10 shrink-0 overflow-hidden rounded-[var(--radius-xs)] bg-raised">{url && <img src={url} alt="" loading="lazy" className="h-full w-full object-cover" />}</div>;
}

function Editor({ albums, songs, onClose }: { albums: Album[]; songs: Song[]; onClose: () => void }) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [albumIds, setAlbumIds] = useState(albums.map((a) => a.id));
  const [picked, setPicked] = useState(songs);
  const [busy, setBusy] = useState(false);
  const [hints, setHints] = useState<string[]>([]);

  useEffect(() => { // найчастіше прослухані пісні — готові підказки для пошуку
    let active = true;
    api<{ topTracks: { title: string; artist: string }[] }>("/analytics/me/listening?period=all").then(
      (s) => { if (active) setHints(s.topTracks.slice(0, 6).map((t) => `${t.artist} ${t.title}`)); }, () => undefined);
    return () => { active = false; };
  }, []);

  // Бал разом з піснями (2.8); за однакового балу вище те, що слухали частіше
  const best = useMemo(() => {
    const plays = new Map(db.listensOf(db.me.id).map((l) => [l.albumId, l.plays]));
    return db.ratingsOf(db.me.id)
      .map((r) => ({ ...albumRow(albumsById.get(r.albumId)!), score: r.value ?? r.score }))
      .sort((a, b) => b.score - a.score || (plays.get(b.key) ?? 0) - (plays.get(a.key) ?? 0));
  }, [db]);
  const addAlbum = async (row: Row, online: boolean) => {
    let id = row.key;
    if (online) {
      setBusy(true);
      const added = await run(async () => { id = (await api<{ id: string }>("/catalog/import", "POST", { source: "apple", id: row.key, country: "ua" })).id; });
      setBusy(false);
      if (!added) return;
    }
    setAlbumIds((ids) => (ids.includes(id) || ids.length >= LIMIT ? ids : [...ids, id]));
  };
  const save = async () => {
    setBusy(true);
    const saved = await run(() => api("/users/me/top", "PUT", { albums: albumIds, songs: picked.map((s) => s.id) }));
    setBusy(false);
    if (saved) { toast("Топ 5 збережено"); onClose(); }
  };

  return (
    <div className="rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:p-6">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <Picker id="albums" title="Альбоми" full="Уже 5 альбомів. Приберіть один, щоб додати інший." rows={albumIds.flatMap((id) => albumsById.get(id) ?? []).map(albumRow)}
          onOrder={(keys) => setAlbumIds(keys)} suggestions={best.filter((r) => !albumIds.includes(r.key))} busy={busy}
          find={(q) => db.search(q).albums.slice(0, 30).map(albumRow)}
          fromOnline={(r) => r.albums.map((a) => ({ key: a.id, title: a.title, artist: a.artist, coverUrl: a.coverUrl }))} onAdd={addAlbum} />
        <Picker id="songs" title="Пісні" full="Уже 5 пісень. Приберіть одну, щоб додати іншу." rows={picked.map(songRow)}
          onOrder={(keys) => setPicked(keys.map((k) => picked.find((s) => s.id === k)!))} suggestions={[]} hints={hints} busy={busy}
          find={() => []} fromOnline={(r) => r.songs.map(songRow)}
          onAdd={(r) => setPicked((s) => (s.some((x) => x.id === r.key) || s.length >= LIMIT ? s : [...s, { id: r.key, title: r.title, artist: r.artist, coverUrl: r.coverUrl }]))} />
      </div>
      <div className="mt-6 flex gap-2">
        <Button variant="primary" disabled={busy} onClick={save}>Зберегти</Button>
        <Button variant="ghost" disabled={busy} onClick={onClose}>Скасувати</Button>
      </div>
    </div>
  );
}

function Picker({ id, title, full, rows, onOrder, onAdd, find, fromOnline, suggestions, hints = [], busy }: {
  id: string; title: string; full: string; rows: Row[]; onOrder: (keys: string[]) => void; onAdd: (row: Row, online: boolean) => void;
  find: (q: string) => Row[]; fromOnline: (r: Online) => Row[]; suggestions: Row[]; hints?: string[]; busy: boolean;
}) {
  const [q, setQ] = useState("");
  const [online, setOnline] = useState<{ q: string; rows: Row[]; failed?: boolean }>({ q: "", rows: [] });
  const term = q.trim();
  const convert = useRef(fromOnline);
  convert.current = fromOnline;

  useEffect(() => {
    if (term.length < 2) return;
    let active = true;
    const timer = setTimeout(() => {
      api<Online>(`/search/online?q=${encodeURIComponent(term.slice(0, 100))}`).then(
        (r) => { if (active) setOnline({ q: term, rows: convert.current(r).slice(0, 8) }); },
        () => { if (active) setOnline({ q: term, rows: [], failed: true }); });
    }, 400);
    return () => { active = false; clearTimeout(timer); };
  }, [term]);

  const keys = rows.map((r) => r.key);
  const same = (a: Row, b: Row) => a.title.toLowerCase() === b.title.toLowerCase() && a.artist.toLowerCase() === b.artist.toLowerCase();
  const local = term.length < 2 ? suggestions : find(term);
  const remote = term.length < 2 || online.q !== term ? [] : online.rows.filter((r) => !local.some((l) => same(l, r)));
  const found = [...local.map((r) => ({ r, online: false })), ...remote.map((r) => ({ r, online: true }))]
    .filter(({ r }) => !keys.includes(r.key) && !rows.some((x) => same(x, r)));
  const move = (i: number, by: number) => { const next = [...keys]; [next[i], next[i + by]] = [next[i + by], next[i]]; onOrder(next); };
  const iconButton = "pressable grid h-8 w-8 shrink-0 place-items-center rounded-[var(--radius-sm)] text-ink-2 hover:bg-raised hover:text-ink disabled:opacity-30";

  return (
    <section aria-labelledby={`pick-${id}`} className="min-w-0">
      <h3 id={`pick-${id}`} className="font-semibold">{title} <span className="num text-sm font-normal text-ink-3">{rows.length} з {LIMIT}</span></h3>
      <ol className="mt-3 space-y-1">
        {rows.map((r, i) => (
          <li key={r.key} className="flex items-center gap-3 py-1 text-sm">
            <span className="num w-4 shrink-0 text-center font-semibold text-ink-2">{i + 1}</span>
            <Thumb url={r.coverUrl} />
            <div className="min-w-0 flex-1"><p className="truncate font-medium">{r.title}</p><p className="truncate text-ink-3">{r.artist}</p></div>
            <div className="flex shrink-0">
              <button type="button" className={iconButton} aria-label={`Вище: ${r.title}`} disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp size={16} /></button>
              <button type="button" className={iconButton} aria-label={`Нижче: ${r.title}`} disabled={i === rows.length - 1} onClick={() => move(i, 1)}><ArrowDown size={16} /></button>
              <button type="button" className={iconButton} aria-label={`Прибрати: ${r.title}`} onClick={() => onOrder(keys.filter((k) => k !== r.key))}><X size={16} /></button>
            </div>
          </li>
        ))}
      </ol>
      {rows.length >= LIMIT ? <p className="mt-3 text-sm text-ink-3">{full}</p> : (
        <div className="mt-3">
          <label htmlFor={`find-${id}`} className="sr-only">Знайти: {title.toLowerCase()}</label>
          <Input id={`find-${id}`} value={q} maxLength={100} onChange={(e) => setQ(e.target.value)} placeholder={id === "songs" ? "Назва пісні або виконавець" : "Назва альбому або виконавець"} />
          {term.length < 2 && hints.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {hints.map((h) => <button type="button" key={h} onClick={() => setQ(h)} className="pressable max-w-full truncate rounded-full border border-line px-3 py-1.5 text-sm text-ink-2 hover:border-line-strong hover:text-ink">{h}</button>)}
            </div>
          )}
          {term.length < 2 && found.length > 0 && <p className="mt-3 text-sm text-ink-3">Ваші оцінені альбоми, бал разом з піснями</p>}
          <ul className="mt-2 max-h-80 overflow-y-auto overscroll-contain">
            {found.map(({ r, online: far }) => (
              <li key={r.key}>
                <button type="button" disabled={busy} aria-label={`Додати: ${r.title}, ${r.artist}`} onClick={() => { onAdd(r, far); setQ(""); }}
                  className="pressable flex w-full items-center gap-3 rounded-[var(--radius-sm)] px-2 py-1.5 text-left text-sm hover:bg-raised">
                  <Thumb url={r.coverUrl} />
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{r.title}</span><span className="block truncate text-ink-3">{r.artist}</span></span>
                  {r.score !== undefined && <span className="num shrink-0 font-semibold">{fmt(r.score)}</span>}
                  <Plus size={16} className="shrink-0 text-ink-3" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
          {term.length >= 2 && (online.q !== term ? <p className="mt-2 text-sm text-ink-3" role="status">Шукаємо…</p>
            : online.failed ? <p className="mt-2 text-sm text-warning">Онлайн-пошук зараз недоступний</p>
            : found.length === 0 && <p className="mt-2 text-sm text-ink-3">Нічого не знайдено</p>)}
        </div>
      )}
    </section>
  );
}
