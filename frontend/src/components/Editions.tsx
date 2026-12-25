import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { api } from "@/api/client";
import { artistOf, useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { useApp } from "@/store/app";
import { count, year } from "@/lib/format";
import { Button, Input, useToast } from "./ui";

/** Згорнутий список прихованих видань; модератор може повернути видання окремим альбомом. */
export function Editions({ album }: { album: Album }) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!album.editions.length) return null;

  const split = async (id: string, title: string) => {
    if (!window.confirm(`Зробити «${title}» знову окремим альбомом? Його оцінки й рецензії повернуться до нього.`)) return;
    setBusy(true);
    if (await run(() => api(`/admin/albums/${id}/split`, "POST"))) toast("Видання роз'єднано");
    setBusy(false);
  };
  return (
    <details className="group rounded-[var(--radius-lg)] border border-line bg-surface p-5">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-semibold [&::-webkit-details-marker]:hidden">
        <span>Інші видання <span className="num font-normal text-ink-3">{album.editions.length}</span></span>
        <ChevronDown size={18} aria-hidden="true" className="text-ink-3 transition-transform duration-150 group-open:rotate-180" />
      </summary>
      <p className="mt-3 text-sm text-ink-2">Оцінки всіх видань рахуються разом, від кожної людини одна.</p>
      <ul className="mt-3 divide-y divide-line text-sm">
        {album.editions.map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-3 py-2.5">
            <span className="min-w-0 break-words">{e.title} <span className="num text-ink-3">· {year(e.year)}</span></span>
            {db.me.role !== "user" && <Button size="sm" disabled={busy} onClick={() => void split(e.id, e.title)} aria-label={`Роз'єднати ${e.title}`}>Роз'єднати</Button>}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Дії модератора на сторінці альбому: об'єднання з нерозпізнаним двійником і альбом тижня. */
export function AlbumTools({ album }: { album: Album }) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const found = (q.trim() ? db.search(q).albums : db.albumsOf(album.artistId)).filter((a) => a.id !== album.id).slice(0, 8);

  const act = async (request: () => Promise<unknown>, done: string) => {
    setBusy(true);
    if (await run(request)) toast(done);
    setBusy(false);
  };
  const merge = (into: Album) => {
    if (window.confirm(`Зробити «${album.title}» виданням альбому «${into.title}» (${artistOf(into).name})? Оцінки перейдуть туди. Це можна скасувати.`)) {
      void act(() => api(`/admin/albums/${album.id}/merge`, "POST", { into: into.id }), "Альбоми об'єднано");
    }
  };
  return (
    <section aria-labelledby="tools" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
      <h2 id="tools" className="font-semibold">Модерація</h2>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>Об'єднати з…</Button>
        <Button size="sm" disabled={busy || db.weekly?.id === album.id} onClick={() => void act(() => api("/admin/weekly", "PUT", { album_id: album.id }), "Тепер це альбом тижня")}>
          {db.weekly?.id === album.id ? "Це альбом тижня" : "Зробити альбомом тижня"}
        </Button>
      </div>
      {open && (
        <div className="mt-4">
          <label htmlFor="merge-into" className="mb-1.5 block text-sm text-ink-2">Головний альбом, у який перейдуть оцінки</label>
          <Input id="merge-into" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Назва або артист" />
          <ul className="mt-2 text-sm">
            {found.map((a) => (
              <li key={a.id}>
                <button type="button" disabled={busy} onClick={() => merge(a)} className="pressable w-full rounded-[var(--radius-sm)] px-2 py-2 text-left hover:bg-raised">
                  <span className="block font-medium">{a.title}</span>
                  <span className="num block text-ink-3">{artistOf(a).name} · {year(a.year)} · {count(db.stats(a.id).count, ["оцінка", "оцінки", "оцінок"])}</span>
                </button>
              </li>
            ))}
            {!found.length && <li className="px-2 py-2 text-ink-3">Нічого не знайдено</li>}
          </ul>
        </div>
      )}
    </section>
  );
}
