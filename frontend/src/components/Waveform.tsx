import { cn } from "@/lib/cn";
import { count, score as fmt } from "@/lib/format";

const SUB = 4; // тонких смужок на один кошик оцінок

/**
 * Фірмовий елемент MusicMind: розподіл оцінок, намальований як звукова хвиля.
 * 10 кошиків (0,5 … 5,0) × 4 тонкі смужки однакової висоти, симетрично від осі.
 * Власна оцінка користувача підсвічена акцентом і позначена «головкою відтворення».
 */
export function Waveform({ distribution, mine, height = 72, compact }: {
  distribution: number[]; mine?: number; height?: number; compact?: boolean;
}) {
  const max = Math.max(1, ...distribution);
  const total = distribution.reduce((a, b) => a + b, 0);
  const mineIdx = mine ? Math.round(mine * 2) - 1 : -1;
  const half = height / 2 - 2;

  return (
    <figure className="w-full">
      <div className="relative flex items-center" style={{ height }} aria-hidden="true">
        <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
        {distribution.map((n, i) => {
          const h = Math.max(1.5, (n / max) * half);
          const isMine = i === mineIdx;
          return (
            <div key={i} className="relative flex h-full flex-1 items-center justify-center gap-[2px] px-[2px]">
              {Array.from({ length: SUB }, (_, j) => (
                <span
                  key={j}
                  className={cn(
                    "w-full max-w-[4px] rounded-full transition-[height,background-color] duration-300 [transition-timing-function:var(--ease-out)]",
                    isMine ? "bg-accent" : i >= 7 ? "bg-ink-2/75" : "bg-ink-3/60",
                  )}
                  style={{ height: h * 2 }}
                />
              ))}
              {isMine && !compact && (
                <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-accent/50">
                  <span className="absolute -top-4 left-1/2 -translate-x-1/2 text-[11px] font-semibold text-accent">ви</span>
                </span>
              )}
            </div>
          );
        })}
      </div>
      {!compact && (
        <div className="num mt-2 flex justify-between text-xs text-ink-3" aria-hidden="true">
          <span>0,5</span><span>2,5</span><span>5,0</span>
        </div>
      )}
      <table className="sr-only">
        <caption>Розподіл оцінок: {count(total, ["оцінка", "оцінки", "оцінок"])}</caption>
        <tbody>
          {distribution.map((n, i) => (
            <tr key={i}><th scope="row">{fmt((i + 1) / 2)}</th><td>{n}</td></tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
