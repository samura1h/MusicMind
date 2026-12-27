import { useState } from "react";
import { Heart } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import type { Album, Artist } from "@/api/types";
import { useApp } from "@/store/app";
import { cn } from "@/lib/cn";
import { useToast } from "./ui";

type Look = { label?: boolean; className?: string };

/** Сердечко: додати виконавця до улюблених або прибрати. `label` — кнопка з текстом для сторінки артиста. */
export function HeartButton({ artist, ...look }: { artist: Artist } & Look) {
  return <Toggle path={`/users/me/artists/${artist.id}`} name={artist.name} what="Улюблений виконавець" saved={useDb().favouriteArtists.includes(artist.id)} {...look} />;
}

/** Улюблений альбом вибирають самі: висока оцінка його таким не робить. */
export function AlbumHeart({ album, ...look }: { album: Album } & Look) {
  return <Toggle path={`/users/me/albums/${album.id}`} name={album.title} what="Улюблений альбом" saved={useDb().me.favorites.includes(album.id)} {...look} />;
}

function Toggle({ path, name, what, saved, label, className }: { path: string; name: string; what: string; saved: boolean } & Look) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [next, setNext] = useState<boolean | null>(null); // поки сервер відповідає, показуємо вже новий стан
  const loved = next ?? saved;

  const toggle = async () => {
    if (next !== null) return;
    if (db.signedIn) setNext(!saved);
    if (await run(() => api(path, saved ? "DELETE" : "PUT"))) {
      toast(saved ? `${name}: прибрано з улюблених` : `${name}: додано до улюблених`);
    }
    setNext(null);
  };

  return (
    <button type="button" onClick={() => void toggle()} aria-pressed={loved}
      aria-label={label ? undefined : `${what}: ${name}`} title={loved ? "Прибрати з улюблених" : "Додати до улюблених"}
      className={cn("pressable inline-flex items-center justify-center gap-2 border", loved ? "text-accent" : "text-ink-2 hover:text-ink",
        label ? "h-10 rounded-[var(--radius-sm)] border-line bg-raised px-4 text-[15px] hover:border-line-strong hover:bg-overlay" : "h-10 w-10 shrink-0 rounded-full border-line-strong bg-overlay", className)}>
      <Heart key={String(loved)} size={18} aria-hidden="true" fill={loved ? "currentColor" : "none"} className={loved ? "score-pop" : undefined} />
      {label && <span className="text-ink">{loved ? "В улюблених" : "Додати до улюблених"}</span>}
    </button>
  );
}
