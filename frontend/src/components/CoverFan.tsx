import { useState } from "react";
import { Link } from "react-router-dom";
import { artistOf, useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";
import { Cover } from "./Cover";

const SIZE = 200, STEP = 72, TILT = 5;

/** Обкладинки віялом для шапки сторінки (лише на широкому екрані). Та, на яку навели, випрямляється й виходить наперед, сусідні розступаються. */
export function CoverFan({ albums, max = 3, className }: { albums: Album[]; max?: number; className?: string }) {
  const [active, setActive] = useState<number | null>(null);
  const shown = albums.slice(0, max);
  if (shown.length === 0) return null;
  const pointed = active === null ? undefined : shown[active];
  return (
    <div className={cn("hidden shrink-0 lg:block", className)} style={{ width: SIZE + STEP * (shown.length - 1) + 32 }}>
      <ul className="relative" style={{ height: SIZE + 56 }} onMouseLeave={() => setActive(null)}>
        {shown.map((a, i) => {
          const away = active === null || active === i ? 0 : Math.sign(i - active) * 22;
          const rest = `translate(${away}px, ${i * 5}px) rotate(${(i - (shown.length - 1) / 2) * TILT}deg)`;
          return (
            // Рамка нерухома, рухається лише обкладинка: інакше на краю наведення миготіло б
            <li key={a.id} className="absolute top-4" style={{ width: SIZE, left: 8 + i * STEP, zIndex: active === i ? 20 : 10 - i }}>
              <Link to={`/album/${a.id}`} aria-label={`${a.title}, ${artistOf(a).name}`} className="block"
                onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
                <span className="block transition-transform duration-300 ease-out" style={{ transform: active === i ? "translateY(-10px) scale(1.08)" : rest }}>
                  <Cover album={a} priority />
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <p aria-hidden="true" className={cn("h-5 truncate text-center text-sm text-ink-2 transition-opacity duration-150", pointed ? "opacity-100" : "opacity-0")}>
        {pointed && <><span className="font-medium text-ink">{pointed.title}</span> · {artistOf(pointed).name}</>}
      </p>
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
