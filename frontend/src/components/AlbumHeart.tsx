import { useState } from "react";
import { Heart } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { useApp } from "@/store/app";
import { cn } from "@/lib/cn";
import { useToast } from "./ui";

/** Улюблений альбом вибирають самі: висока оцінка його таким не робить. */
export function AlbumHeart({ album }: { album: Album }) {
  const db = useDb();
  const saved = db.me.favorites.includes(album.id);
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [next, setNext] = useState<boolean | null>(null); // поки сервер відповідає, показуємо вже новий стан
  const loved = next ?? saved;

  const toggle = async () => {
    if (next !== null) return;
    if (db.signedIn) setNext(!saved);
    if (await run(() => api(`/users/me/albums/${album.id}`, saved ? "DELETE" : "PUT"))) {
      toast(saved ? `${album.title}: прибрано з улюблених` : `${album.title}: додано до улюблених`);
    }
    setNext(null);
  };

  return (
    <button type="button" onClick={() => void toggle()} aria-pressed={loved} title={loved ? "Прибрати з улюблених" : "Додати до улюблених"}
      className={cn("pressable inline-flex h-10 items-center justify-center gap-2 rounded-[var(--radius-sm)] border border-line bg-raised px-4 text-[15px] hover:border-line-strong hover:bg-overlay", loved ? "text-accent" : "text-ink-2 hover:text-ink")}>
      <Heart key={String(loved)} size={18} aria-hidden="true" fill={loved ? "currentColor" : "none"} className={loved ? "score-pop" : undefined} />
      <span className="text-ink">{loved ? "В улюблених" : "Додати до улюблених"}</span>
    </button>
  );
}
