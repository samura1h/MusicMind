import { useApp } from "@/store/app";
import { ScoreBadge } from "./ui";
import type { AlbumDetails } from "@/api/types";
import { fullDate, score as fmt } from "@/lib/format";

/** Як змінювалася моя оцінка: колишні з історії та теперішня. */
export function RatingHistory({ albumId, before }: { albumId: string; before: AlbumDetails["history"] }) {
  const now = useApp((s) => s.data?.ratings.find((r) => r.albumId === albumId && r.userId === s.data?.me?.id));
  if (!before.length || !now) return null;
  const history = [...before, now];
  const change = history.at(-1)!.score - history[0].score;
  return (
    <section aria-labelledby="history" className="mt-5">
      <h2 id="history" className="text-sm font-medium text-ink-2">
        {change === 0 ? "Ви повернулися до першої оцінки" : <>З першої оцінки альбом {change > 0 ? "виріс" : "опустився"} на <span className="num">{fmt(Math.abs(change))}</span></>}
      </h2>
      <ol className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
        {history.slice(-8).map((h, i) => (
          <li key={i} className="flex items-center gap-2 text-sm text-ink-3"><ScoreBadge value={h.score} size="sm" /> {fullDate(h.date)}</li>
        ))}
      </ol>
    </section>
  );
}
