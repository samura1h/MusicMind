import { useState } from "react";
import { ImageUp } from "lucide-react";
import { api } from "@/api/client";
import type { Artist } from "@/api/types";
import { useApp } from "@/store/app";
import { compact } from "@/lib/format";
import { Button, Input, Skeleton, useToast } from "./ui";

interface Candidate { id: number; name: string; fans: number; imageUrl: string }

/** Модератор замінює фото артиста: одне з Deezer, за адресою або жодного. */
export function PhotoPicker({ artist }: { artist: Artist }) {
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [found, setFound] = useState<Candidate[] | null>(null);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);

  const show = () => {
    setOpen(!open);
    if (!open && !found) api<Candidate[]>(`/admin/artists/${artist.id}/photos`).then(setFound, (e: Error) => { setFound([]); toast(e.message); });
  };
  const put = async (body: object) => {
    setBusy(true);
    if (await run(() => api(`/admin/artists/${artist.id}/photo`, "PUT", body))) { toast("Фото змінено"); setOpen(false); setUrl(""); }
    setBusy(false);
  };
  return (
    <div className="mt-6">
      <Button size="sm" aria-expanded={open} onClick={show}><ImageUp size={16} aria-hidden="true" /> Замінити фото</Button>
      {open && (
        <div className="mt-4 max-w-2xl rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          {!found ? <Skeleton className="h-28" /> : found.length === 0 ? <p className="text-sm text-ink-2">У Deezer фото за цією назвою немає.</p> : (
            <ul className="grid grid-cols-3 gap-4 sm:grid-cols-5">
              {found.map((c) => (
                <li key={c.id}>
                  <button type="button" disabled={busy} onClick={() => void put({ deezer_id: c.id })} className="pressable w-full text-center text-sm hover:text-accent">
                    <img src={c.imageUrl} alt="" className="aspect-square w-full rounded-full bg-raised object-cover" />
                    <span className="mt-2 block truncate">{c.name}</span>
                    <span className="num block truncate text-xs text-ink-3">{compact(c.fans)} у Deezer</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <form className="mt-5 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void put({ url: url.trim() }); }}>
            <label htmlFor="photo-url" className="sr-only">Адреса фото</label>
            <Input id="photo-url" type="url" pattern="https://.+" required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://… адреса іншого фото" className="min-w-0 flex-1 basis-56" />
            <Button type="submit" disabled={busy}>Поставити</Button>
            {artist.imageUrl && <Button type="button" variant="ghost" disabled={busy} onClick={() => void put({})}>Без фото</Button>}
          </form>
        </div>
      )}
    </div>
  );
}
