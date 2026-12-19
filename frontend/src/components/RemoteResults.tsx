import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useApp } from "@/store/app";
import { Button, useToast } from "@/components/ui";

interface Remote { mbid: string; title: string; artist: string; year: number | null }

/** Алгоритм А1: чого немає в каталозі, шукаємо в MusicBrainz і додаємо на вимогу. */
export function RemoteResults({ q }: { q: string }) {
  const [state, setState] = useState<{ q: string; items: Remote[]; warning: string | null }>({ q: "", items: [], warning: null });
  const [adding, setAdding] = useState("");
  const reload = useApp((s) => s.reload);
  const navigate = useNavigate();
  const toast = useToast();

  useEffect(() => {
    if (q.trim().length < 3) return;
    let active = true;
    const timer = setTimeout(() => {
      api<{ remote: Remote[]; warning: string | null }>(`/search?q=${encodeURIComponent(q.trim())}`)
        .then((r) => active && setState({ q, items: r.remote, warning: r.warning }))
        .catch((e: Error) => active && setState({ q, items: [], warning: e.message }));
    }, 500);
    return () => { active = false; clearTimeout(timer); };
  }, [q]);

  if (state.q !== q || (!state.items.length && !state.warning)) return null;

  const open = async (mbid: string) => {
    setAdding(mbid);
    try {
      const album = await api<{ id: string }>(`/albums/mbid/${mbid}`);
      await reload();
      navigate(`/album/${album.id}`);
    } catch (e) {
      toast((e as Error).message);
      setAdding("");
    }
  };

  return (
    <section aria-labelledby="remote" className="mt-10">
      <h2 id="remote" className="mb-2 text-xl font-semibold">Ще в MusicBrainz</h2>
      {state.warning && <p className="text-sm text-warning">{state.warning}</p>}
      <ul className="divide-y divide-line">
        {state.items.map((r) => (
          <li key={r.mbid} className="flex items-center justify-between gap-4 py-3">
            <div className="min-w-0">
              <p className="truncate font-medium">{r.title}</p>
              <p className="truncate text-sm text-ink-2">{r.artist}{r.year && <> · <span className="num">{r.year}</span></>}</p>
            </div>
            <Button size="sm" disabled={adding !== ""} onClick={() => open(r.mbid)}>
              {adding === r.mbid ? "Завантажуємо…" : "Додати й відкрити"}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
