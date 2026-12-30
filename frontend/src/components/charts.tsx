import { PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/cn";

/** Довгий жанр пишемо у два рядки: на телефоні в один він не вміщається. */
function GenreTick({ x = 0, y = 0, textAnchor, payload }: { x?: number | string; y?: number | string; textAnchor?: "start" | "middle" | "end" | "inherit"; payload?: { value: string } }) {
  const words = (payload?.value ?? "").split(" ");
  const half = Math.ceil(words.length / 2);
  const lines = words.length > 1 ? [words.slice(0, half).join(" "), words.slice(half).join(" ")] : words;
  // угорі й унизу два рядки відсуваємо від графіка (його висота 300), інакше вони лягають на вершину
  const first = lines.length === 1 ? 4 : textAnchor !== "middle" ? -3 : Number(y) < 150 ? -12 : 6;
  return (
    <text x={x} y={y} textAnchor={textAnchor} fill="var(--color-ink-2)" fontSize={12}>
      {lines.map((line, i) => <tspan key={i} x={x} dy={i ? 14 : first}>{line}</tspan>)}
    </text>
  );
}

/** Радар до 8 жанрів профілю смаку (формула 2.3), нормовано до 0–100; осі добирає lib/genreFamily. */
export function TasteRadar({ tags, compareTags, compareName }: {
  tags: [string, number][]; compareTags?: Record<string, number>; compareName?: string;
}) {
  const top = tags.slice(0, 8);
  const max = top[0]?.[1] || 1;
  const cmpMax = compareTags ? Math.max(...Object.values(compareTags), 0.0001) : 1;
  const data = top.map(([tag, v]) => ({
    tag,
    me: Math.round((v / max) * 100),
    other: compareTags ? Math.round((Math.max(0, compareTags[tag] ?? 0) / cmpMax) * 100) : 0,
  }));
  return (
    <div className="h-[300px] w-full" role="img" aria-label={`Профіль смаку: ${top.map(([t, v]) => `${t} ${Math.round((v / max) * 100)}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="66%" margin={{ top: 8, right: 36, bottom: 8, left: 36 }}>
          <PolarGrid stroke="var(--color-line)" />
          <PolarAngleAxis dataKey="tag" tick={(props) => <GenreTick {...props} />} />
          {compareTags && (
            <Radar name={compareName} dataKey="other" stroke="var(--color-series-2)" fill="var(--color-series-2)" fillOpacity={0.14} strokeWidth={1.5} isAnimationActive={false} />
          )}
          <Radar name="Ви" dataKey="me" stroke="var(--color-accent)" fill="var(--color-accent)" fillOpacity={0.22} strokeWidth={2} isAnimationActive={false} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Горизонтальні смуги: підпис, смуга, значення — для десятиліть і топ-артистів. */
export function BarList({ rows, format = String, accentFirst, wide }: {
  rows: { label: string; value: number }[]; format?: (n: number) => string; accentFirst?: boolean; wide?: boolean;
}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2.5">
      {rows.map((r, i) => (
        <li key={r.label} className={cn("grid items-center gap-3 text-sm", wide ? "grid-cols-[9rem_1fr_3rem]" : "grid-cols-[5.5rem_1fr_3rem]")}>
          <span className="num truncate text-ink-2" title={r.label}>{r.label}</span>
          <span className="h-2.5 rounded-full bg-raised">
            <span
              className={cn("block h-full rounded-full", accentFirst && i === 0 ? "bg-accent" : "bg-series-2/80")}
              style={{ width: `${(r.value / max) * 100}%` }}
            />
          </span>
          <span className="num text-right text-ink">{format(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Шкала 0–1 з позначкою: для індексів різноманітності та мейнстримності. */
export function IndexMeter({ value, left, right }: { value: number; left: string; right: string }) {
  return (
    <div>
      <div className="relative h-2 rounded-full bg-gradient-to-r from-raised to-overlay">
        <span
          className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ground bg-accent"
          style={{ left: `${value * 100}%` }}
        />
      </div>
      <div className="mt-2 flex justify-between text-xs text-ink-3"><span>{left}</span><span>{right}</span></div>
    </div>
  );
}
