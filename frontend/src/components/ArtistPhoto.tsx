import { useState } from "react";
import { useDb } from "@/api/db";
import type { Artist } from "@/api/types";
import { cn } from "@/lib/cn";
import { Cover } from "./Cover";

/** Фото гурту чи виконавця з Deezer; поки його немає — обкладинка альбому або перша літера. */
export function ArtistPhoto({ artist, className, priority }: { artist: Artist; className?: string; priority?: boolean }) {
  const db = useDb();
  const [failed, setFailed] = useState(false);
  const shape = cn("aspect-square w-full rounded-full", className);
  if (artist.imageUrl && !failed) {
    return (
      <img src={artist.imageUrl} alt="" loading={priority ? "eager" : "lazy"} onError={() => setFailed(true)}
        className={cn(shape, "bg-raised object-cover shadow-[0_8px_24px_-12px_rgb(0_0_0/0.8)]")} />
    );
  }
  const album = db.albumsOf(artist.id)[0];
  if (album) return <Cover album={album} className={shape} priority={priority} />;
  return <span aria-hidden="true" className={cn(shape, "grid place-items-center bg-raised font-semibold text-ink-3")}>{artist.name[0]}</span>;
}
