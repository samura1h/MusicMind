import { useState } from "react";
import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";

/** Фільтр теплого світла: синє й бірюзове стають тепло-коричневими. Один на сторінку, у AppShell. */
export function WarmLight() {
  return (
    <svg aria-hidden="true" width="0" height="0" className="absolute">
      <filter id="warm-light" colorInterpolationFilters="sRGB">
        <feColorMatrix values=".65 0 .35 0 0  .15 .65 .05 0 0  .25 .35 .1 0 0  0 0 0 1 0" />
      </filter>
    </svg>
  );
}

/** Світло обкладинки: сама обкладинка, розмита й пригашена до фону сторінки. Батько має бути `relative`. */
export function Backdrop({ album, page }: { album: Pick<Album, "coverUrl"> & { palette: readonly string[] }; /** На всю ширину сторінки, а не лише блоку. */ page?: boolean }) {
  const [failed, setFailed] = useState(false);
  return (
    <div
      aria-hidden="true"
      className={cn(
        "pointer-events-none absolute -z-10 overflow-hidden",
        page ? "-top-8 left-1/2 h-[640px] w-screen -translate-x-1/2 md:-top-10" : "inset-0 rounded-[inherit]",
      )}
    >
      {album.coverUrl && !failed ? (
        <img src={album.coverUrl} alt="" onError={() => setFailed(true)} className="h-full w-full scale-125 object-cover opacity-60 [filter:url(#warm-light)_blur(64px)_brightness(.6)_saturate(1.5)]" />
      ) : (
        <div className="h-full w-full opacity-40 [filter:url(#warm-light)]" style={{ background: album.palette[0] }} />
      )}
      <div className={cn("absolute inset-0 bg-gradient-to-b", page ? "from-ground/25 via-ground/55 to-ground" : "from-surface/35 to-surface/90")} />
    </div>
  );
}
