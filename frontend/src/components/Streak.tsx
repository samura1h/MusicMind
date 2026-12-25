import { useEffect, useState } from "react";
import { api } from "@/api/client";
import { cn } from "@/lib/cn";
import { count, plural } from "@/lib/format";

interface StreakData { current: number; longest: number; today: boolean; days: { date: string; plays: number }[] }
const long = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "long", timeZone: "UTC" });
const monthName = new Intl.DateTimeFormat("uk-UA", { month: "long", year: "numeric", timeZone: "UTC" });
const plays = (n: number) => count(n, ["прослуховування", "прослуховування", "прослуховувань"]);
const daysWord = (n: number) => plural(n, ["день", "дні", "днів"]);
// Один колір від темного до світлого: що більше прослухано, то яскравіше
const tones = ["bg-raised", "bg-series-2/30", "bg-series-2/50", "bg-series-2/75", "bg-series-2"];

/** Серія днів з музикою й календар року. */
export function Streak() {
  const [data, setData] = useState<StreakData | null>(null);
  useEffect(() => {
    let active = true;
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    api<StreakData>(`/analytics/me/streak?tz=${encodeURIComponent(tz)}`).then((d) => { if (active) setData(d); }, () => undefined);
    return () => { active = false; };
  }, []);
  if (!data || data.longest === 0) return null;

  // Рівні за квартилями днів з музикою: один рекордний день не робить решту однаково темними
  const heard = data.days.map((d) => d.plays).filter((n) => n > 0).sort((a, b) => a - b);
  const quarter = (q: number) => heard[Math.floor((heard.length - 1) * q)] ?? 1;
  const level = (n: number) => (n === 0 ? 0 : n <= quarter(0.25) ? 1 : n <= quarter(0.5) ? 2 : n <= quarter(0.75) ? 3 : 4);
  const lead = (new Date(data.days[0].date).getUTCDay() + 6) % 7; // тиждень починається з понеділка
  const cells = [...Array<null>(lead).fill(null), ...data.days];
  const weeks = Array.from({ length: Math.ceil(cells.length / 7) }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  const months = new Map<string, { days: number; plays: number }>();
  for (const d of data.days) {
    const name = monthName.format(new Date(d.date)), m = months.get(name) ?? { days: 0, plays: 0 };
    months.set(name, { days: m.days + Number(d.plays > 0), plays: m.plays + d.plays });
  }

  return (
    <section aria-labelledby="streak" className="mb-6 rounded-[var(--radius-lg)] border border-line bg-surface p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="streak" className="text-lg font-semibold">
          {data.current > 0 ? <><span className="num">{data.current}</span> {daysWord(data.current)} поспіль з музикою</> : "Серія чекає на нову пісню"}
        </h2>
        <p className="num text-sm text-ink-2">Найдовша серія: {data.longest} {daysWord(data.longest)}</p>
      </div>
      {data.current > 0 && !data.today && <p className="mt-1 text-sm text-ink-2">Сьогодні музики ще не було. Увімкніть щось, щоб серія не перервалась.</p>}
      <div className="mt-5 flex gap-[3px]" role="img" aria-label={`Календар року: музика була ${heard.length} з ${data.days.length} днів`}>
        {weeks.map((week, w) => (
          <div key={w} className={cn("min-w-0 flex-1 flex-col gap-[3px]", w < weeks.length - 26 ? "hidden md:flex" : "flex")}>
            {week.map((d, i) => d
              ? <span key={i} title={`${long.format(new Date(d.date))}: ${d.plays ? plays(d.plays) : "без музики"}`} className={cn("aspect-square rounded-[2px]", tones[level(d.plays)])} />
              : <span key={i} className="aspect-square" />)}
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-3 text-sm">
        <details>
          <summary className="w-fit cursor-pointer text-ink-3 hover:text-ink">Показати таблицею</summary>
          <table className="mt-2 text-left">
            <thead className="text-ink-3"><tr><th className="py-1 pr-6 font-medium">Місяць</th><th className="py-1 pr-6 text-right font-medium">Днів</th><th className="py-1 text-right font-medium">Прослуховувань</th></tr></thead>
            <tbody className="num text-ink-2">{[...months].map(([name, m]) => <tr key={name}><td className="py-0.5 pr-6">{name}</td><td className="py-0.5 pr-6 text-right">{m.days}</td><td className="py-0.5 text-right">{m.plays}</td></tr>)}</tbody>
          </table>
        </details>
        <p aria-hidden="true" className="flex items-center gap-1 text-xs text-ink-3">менше {tones.map((t) => <span key={t} className={cn("h-2.5 w-2.5 rounded-[2px]", t)} />)} більше</p>
      </div>
    </section>
  );
}
