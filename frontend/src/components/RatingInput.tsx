import { useState, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";
import { score as fmt, scoreTone } from "@/lib/format";

const STEPS = Array.from({ length: 10 }, (_, i) => (i + 1) / 2);

const words: Record<number, string> = {
  0.5: "Нестерпно", 1: "Дуже погано", 1.5: "Погано", 2: "Слабко", 2.5: "Так собі",
  3: "Непогано", 3.5: "Добре", 4: "Дуже добре", 4.5: "Чудово", 5: "Шедевр",
};

/**
 * Оцінка 0.5–5.0 з кроком 0.5: десять сегментів, як поділки на шкалі гучності.
 * Клавіатура: стрілки змінюють на 0.5, Home/End — крайні значення, Delete — скинути.
 */
export function RatingInput({ value, onChange, label = "Ваша оцінка", compact, total, onPreview }: {
  value?: number; onChange: (v: number | null) => void; label?: string;
  /** Шкала з числом праворуч і підказкою при наведенні: для рядка пісні. */
  compact?: boolean;
  /** Підсумковий бал разом з піснями, якщо він інший. */
  total?: number;
  /** Значення під вказівником, null — вказівник пішов. */
  onPreview?: (v: number | null) => void;
}) {
  const [hover, setHoverState] = useState<number | null>(null);
  const setHover = (v: number | null) => { setHoverState(v); onPreview?.(v); };
  const shown = hover ?? value;
  // Головне число — підсумковий бал; під час наведення показуємо поділку під вказівником
  const result = hover ?? total ?? value;
  const tone = result ? scoreTone(result) : null;
  const word = result ? words[Math.max(0.5, Math.round(result * 2) / 2)] : "";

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

  const scale = (
      <div
        role="slider"
        tabIndex={0}
        aria-label={label}
        aria-valuemin={0.5}
        aria-valuemax={5}
        aria-valuenow={value ?? undefined}
        aria-valuetext={value ? `${fmt(value)} з 5, ${words[value]}` : "Не оцінено"}
        onKeyDown={onKey}
        onMouseLeave={() => setHover(null)}
        className={cn("flex rounded-[var(--radius-sm)]", compact ? "h-8 w-32 shrink-0 gap-0.5 py-1 sm:w-40" : "h-24 items-stretch gap-1 sm:gap-1.5")}
      >
        {STEPS.map((s) => {
          const on = shown !== undefined && s <= shown;
          return (
            <button
              key={s}
              type="button"
              tabIndex={-1}
              aria-hidden="true"
              onMouseEnter={() => setHover(s)}
              onClick={() => onChange(value === s ? null : s)}
              className="group/bar flex flex-1 items-end"
            >
              <span
                className={cn(
                  "block w-full origin-bottom rounded-[3px] transition-[background-color,transform] duration-150 ease-out group-active/bar:scale-y-90",
                  !on && "bg-ink/15",
                )}
                // Поділки ростуть, як гучність, і світлішають за шкалою оцінок
                style={{ height: compact ? "100%" : `${28 + s * 14.4}%`, background: on ? scoreTone(s).bg : undefined }}
              />
            </button>
          );
        })}
      </div>
  );

  if (compact) {
    return (
      <div className="relative flex items-center gap-3">
        {scale}
        <span className={cn("num w-6 text-right font-semibold", hover !== null && "text-accent")} aria-hidden="true">
          {result ? fmt(result) : <span className="font-normal text-ink-3">–</span>}
        </span>
        {hover !== null && (
          // На екранах без миші наведення «залипає» після дотику, тому підказка лише для миші
          <span aria-hidden="true" className="num pointer-events-none absolute bottom-full left-20 z-10 hidden -translate-x-1/2 whitespace-nowrap rounded-[var(--radius-sm)] border border-line bg-overlay px-2 py-1 text-xs [@media(hover:hover)]:block">
            <span className="font-semibold">{fmt(hover)}</span> · {words[hover]}
          </span>
        )}
      </div>
    );
  }

  return (
    <div className="flex items-stretch gap-4 sm:gap-6">
      <div
        className={cn(
          "flex w-28 shrink-0 flex-col items-center justify-center rounded-[var(--radius-lg)] py-3 text-center transition-[background-color,color] duration-150 sm:w-36",
          !tone && "border-2 border-dashed border-line-strong text-ink-2",
        )}
        style={tone ? { background: tone.bg, color: tone.fg } : undefined}
      >
        <span className="text-[13px] font-medium">Ваш бал</span>
        <span key={value ?? 0} className={cn("num score-pop text-5xl leading-[1.1] tracking-tight sm:text-6xl", result ? "font-bold" : "font-light text-ink-3")} data-testid="my-score">{result ? fmt(result) : "–"}</span>
        <span className="text-[13px] font-medium">{word || "Ще немає"}</span>
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-end">
        <span className="mb-2 text-sm font-medium text-ink-2">{value ? "Альбом загалом" : "Як вам альбом загалом?"}</span>
        {scale}
        <div className="num mt-1.5 flex justify-between text-xs text-ink-2" aria-hidden="true"><span>0,5</span><span>5,0</span></div>
      </div>
    </div>
  );
}
