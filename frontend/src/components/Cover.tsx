import { useState } from "react";
import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";

// Обкладинка: справжня з Cover Art Archive, коли є coverUrl;
// інакше — абстрактна заглушка з кольорів альбому (не імітує справжню обкладинку).

function Pattern({ album }: { album: Album }) {
  const [a, b, c] = album.palette;
  const seed = [...album.id].reduce((s, ch) => s + ch.charCodeAt(0), 0);
  switch (album.pattern) {
    case "rings":
      return (
        <>
          <rect width="100" height="100" fill={a} />
          {[42, 32, 22, 12].map((r, i) => (
            <circle key={r} cx={50 + (seed % 7) - 3} cy={54} r={r} fill="none" stroke={i % 2 ? c : b} strokeWidth={i === 0 ? 6 : 3} opacity={0.9 - i * 0.12} />
          ))}
          <circle cx={50 + (seed % 7) - 3} cy={54} r={4} fill={b} />
        </>
      );
    case "bands":
      return (
        <>
          <rect width="100" height="100" fill={a} />
          {Array.from({ length: 7 }, (_, i) => (
            <rect key={i} x="0" y={18 + i * 10} width="100" height={3 + ((seed + i) % 4)} fill={i % 2 ? b : c} opacity={0.35 + (i / 10)} />
          ))}
        </>
      );
    case "grid":
      return (
        <>
          <rect width="100" height="100" fill={a} />
          {Array.from({ length: 25 }, (_, i) => {
            const x = (i % 5) * 18 + 9, y = Math.floor(i / 5) * 18 + 9;
            const on = (seed * (i + 3)) % 5 < 2;
            return <rect key={i} x={x} y={y} width="12" height="12" rx="1" fill={on ? b : c} opacity={on ? 0.95 : 0.25} />;
          })}
        </>
      );
    case "bloom":
      return (
        <>
          <defs>
            <radialGradient id={`g-${album.id}`} cx="42%" cy="44%" r="70%">
              <stop offset="0" stopColor={c} />
              <stop offset="0.45" stopColor={a} />
              <stop offset="1" stopColor={b} />
            </radialGradient>
          </defs>
          <rect width="100" height="100" fill={`url(#g-${album.id})`} />
        </>
      );
    case "split":
    default:
      return (
        <>
          <rect width="100" height="100" fill={a} />
          <rect x="0" y={52 + (seed % 10)} width="100" height="60" fill={b} />
          <rect x={14 + (seed % 20)} y="20" width="22" height="22" fill={c} />
        </>
      );
  }
}

export function Cover({
  album, size = "md", className, priority,
}: { album: Album; size?: "sm" | "md" | "lg" | "xl"; className?: string; priority?: boolean }) {
  const [failed, setFailed] = useState(false);
  const px = { sm: "w-10", md: "w-full", lg: "w-full", xl: "w-full" }[size];
  return (
    <div
      className={cn(
        "relative aspect-square overflow-hidden rounded-[var(--radius-xs)] bg-raised shadow-[0_1px_0_rgb(255_255_255/0.04)_inset,0_8px_24px_-12px_rgb(0_0_0/0.8)]",
        px, className,
      )}
    >
      {album.coverUrl && !failed ? (
        <img
          src={album.coverUrl}
          alt=""
          loading={priority ? "eager" : "lazy"}
          onError={() => setFailed(true)}
          className="h-full w-full object-cover"
        />
      ) : (
        <svg viewBox="0 0 100 100" className="h-full w-full" aria-hidden="true">
          <Pattern album={album} />
        </svg>
      )}
    </div>
  );
}
