import { useState, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";
import { score as fmt } from "@/lib/format";

const STEPS = Array.from({ length: 10 }, (_, i) => (i + 1) / 2);

const words: Record<number, string> = {
  0.5: "Нестерпно", 1: "Дуже погано", 1.5: "Погано", 2: "Слабко", 2.5: "Так собі",
  3: "Непогано", 3.5: "Добре", 4: "Дуже добре", 4.5: "Чудово", 5: "Шедевр",
};

/**
 * Оцінка 0.5–5.0 з кроком 0.5: десять сегментів, як поділки на шкалі гучності.
 * Клавіатура: стрілки змінюють на 0.5, Home/End — крайні значення, Delete — скинути.
 */
export function RatingInput({ value, onChange, label = "Ваша оцінка" }: {
  value?: number; onChange: (v: number | null) => void; label?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const shown = hover ?? value;

  const onKey = (e: KeyboardEvent) => {
    const v = value ?? 0;
    const map: Record<string, number | null> = {
      ArrowRight: Math.min(5, v + 0.5), ArrowUp: Math.min(5, v + 0.5),
      ArrowLeft: Math.max(0.5, v - 0.5), ArrowDown: Math.max(0.5, v - 0.5),
      Home: 0.5, End: 5, Delete: null, Backspace: null,
    };
    if (e.key in map) {
      e.preventDefault();
      onChange(map[e.key]);
    }
  };

  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <span id="rating-label" className="text-sm font-medium text-ink-2">{label}</span>
        <span className="num text-sm text-ink-2" aria-hidden="true">
          {shown ? <><span className="font-semibold text-ink">{fmt(shown)}</span> · {words[shown]}</> : "Ще не оцінено"}
        </span>
      </div>
      <div
        role="slider"
        tabIndex={0}
        aria-labelledby="rating-label"
        aria-valuemin={0.5}
        aria-valuemax={5}
        aria-valuenow={value ?? undefined}
        aria-valuetext={value ? `${fmt(value)} з 5, ${words[value]}` : "Не оцінено"}
        onKeyDown={onKey}
        onMouseLeave={() => setHover(null)}
        className="flex h-11 gap-1 rounded-[var(--radius-sm)]"
      >
        {STEPS.map((s) => {
          const on = shown !== undefined && shown !== null && s <= shown;
          return (
            <button
              key={s}
              type="button"
              tabIndex={-1}
              aria-hidden="true"
              onMouseEnter={() => setHover(s)}
              onClick={() => onChange(value === s ? null : s)}
              className={cn(
                "flex-1 transition-[background-color,transform] duration-150 ease-out active:scale-y-90",
                s % 1 === 0 ? "rounded-r-[5px]" : "rounded-l-[5px]",
                on ? (hover !== null ? "bg-accent-hover" : "bg-accent") : "bg-raised hover:bg-overlay",
              )}
            />
          );
        })}
      </div>
      <div className="mt-1.5 flex justify-between text-xs text-ink-3 num" aria-hidden="true">
        <span>0,5</span><span>5,0</span>
      </div>
    </div>
  );
}
