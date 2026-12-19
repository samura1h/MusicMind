import { PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/cn";

/** Радар 8 найсильніших жанрів профілю смаку (формула 2.3), нормовано до 0–100. */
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
    <div className="h-[300px] w-full" role="img" aria-label={`Профіль смаку: ${top.map(([t]) => t).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="66%" margin={{ top: 8, right: 36, bottom: 8, left: 36 }}>
          <PolarGrid stroke="var(--color-line)" />
          <PolarAngleAxis dataKey="tag" tick={{ fill: "var(--color-ink-2)", fontSize: 12 }} />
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
