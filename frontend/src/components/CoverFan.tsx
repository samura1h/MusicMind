import { useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";
import { Cover } from "./Cover";

/** Три обкладинки віялом для шапки сторінки (лише на широкому екрані). */
export function CoverFan({ albums, className }: { albums: Album[]; className?: string }) {
  if (albums.length === 0) return null;
  return (
    <div className={cn("relative hidden h-[280px] w-[380px] shrink-0 lg:block", className)} aria-hidden="true">
      {albums.slice(0, 3).map((a, i) => (
        <div key={a.id} className="absolute w-[210px]" style={{ zIndex: 3 - i, left: i * 80, top: 24 + i * 6, transform: `rotate(${i * 6 - 4}deg)` }}><Cover album={a} priority /></div>
      ))}
    </div>
  );
}

/** Альбоми, що задають настрій сторінок: найвище оцінені мною, а для гостя — верх чарту. */
export function useMyCovers(): Album[] {
  const db = useDb();
  const plays = new Map(db.listensOf(db.me.id).map((l) => [l.albumId, l.plays]));
  const mine = db.ratingsOf(db.me.id)
    .slice()
    .sort((a, b) => b.score - a.score || (plays.get(b.albumId) ?? 0) - (plays.get(a.albumId) ?? 0))
    .flatMap((r) => db.albums.filter((a) => a.id === r.albumId));
  const heard = [...plays].sort((a, b) => b[1] - a[1]).flatMap(([id]) => db.albums.filter((a) => a.id === id));
  const known = [...new Set([...mine, ...heard])];
  return (known.length ? known : db.chart({}).map((r) => r.album)).filter((a) => a.coverUrl).slice(0, 5);
}
