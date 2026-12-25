import { useEffect, useState } from "react";
import { ChevronDown, ListMusic } from "lucide-react";
import { api } from "@/api/client";
import { useDetails } from "@/api/details";
import { useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { useApp } from "@/store/app";
import { RatingInput } from "./RatingInput";
import { Button, EmptyState, ScoreBadge, Skeleton, useToast } from "./ui";
import { cn } from "@/lib/cn";
import { count, score as fmt, scoreTone } from "@/lib/format";

/** Оцінювати пісні необов'язково, тому шкали сховані за цією кнопкою. */
export function TracksToggle({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <Button size="sm" aria-expanded={open} onClick={onToggle}>
      {open ? "Сховати оцінки пісень" : "Оцінити пісні"}
      <ChevronDown size={16} aria-hidden="true" className={cn("transition-transform duration-150", open && "rotate-180")} />
    </Button>
  );
}

/** Пісні альбому; `rating` показує шкалу біля кожної. Список підвантажується, коли його вперше відкривають. */
export function TrackRatings({ album, rating, onUseAverage }: { album: Album; rating: boolean; onUseAverage?: (score: number) => void }) {
  const db = useDb();
  const setTrackScore = useApp((s) => s.setTrackScore);
  const reload = useApp((s) => s.reload);
  const [state, setState] = useState<"loading" | "empty">("loading");
  const toast = useToast();
  const rateTrack = async (trackId: string, score: number | null) => {
    const before = db.myScore(album.id);
    if (!(await setTrackScore(trackId, score)) || before !== undefined) return;
    // Оцінено 80% пісень: сервер сам поставив бал альбому
    const given = useApp.getState().data?.ratings.find((r) => r.userId === db.me.id && r.albumId === album.id)?.score;
    if (given) toast(`Оцінено більшість пісень, тож альбом отримав ${fmt(given)}`);
  };
  const details = useDetails(album.id);
  const tracks = details?.tracks ?? [];
  const missing = details?.tracks.length === 0;

  useEffect(() => {
    if (!missing || !db.signedIn) return;
    let active = true;
    api<unknown[]>(`/albums/${album.id}/tracks`, "POST").then(
      (tracks) => { if (tracks.length) void reload(); else if (active) setState("empty"); },
      () => { if (active) setState("empty"); },
    );
    return () => { active = false; };
  }, [album.id, missing, db.signedIn, reload]);

  if (details === null) return <EmptyState icon={<ListMusic size={20} />} title="Не вдалося завантажити пісні">Перевірте з'єднання й відкрийте сторінку ще раз.</EmptyState>;
  if (!details || missing) {
    if (!details || (db.signedIn && state === "loading")) {
      return <div className="space-y-2" role="status" aria-label="Завантажуємо пісні">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-9" />)}</div>;
    }
    return (
      <EmptyState icon={<ListMusic size={20} />} title="Списку пісень ще немає">
        {db.signedIn ? "Ні Spotify, ні Deezer не віддали пісень цього альбому. Його можна оцінити загалом." : "Увійдіть, і ми завантажимо пісні альбому."}
      </EmptyState>
    );
  }

  const scores = db.songScores(album.id);
  const average = scores.reduce((a, b) => a + b, 0) / (scores.length || 1);
  const rounded = Math.round(average * 2) / 2;
  const value = db.myValue(album.id);

  return (
    <div>
      {/* Альбом як звукова хвиля: стовпчик кожної пісні виростає, коли її оцінено */}
      {scores.length > 0 && <div aria-hidden="true" className="mb-4 flex h-16 items-center justify-between gap-[3px] rounded-[var(--radius-md)] bg-surface px-4">
        {tracks.map((t) => {
          const value = db.trackScore(t.id);
          return <span key={t.id} title={t.title} className="max-w-2 flex-1 rounded-full transition-[height,background-color] duration-300 [transition-timing-function:var(--ease-out)]"
            style={{ height: value ? `${14 + value * 13}%` : 4, background: value ? scoreTone(value).bg : "var(--color-line-strong)" }} />;
        })}
      </div>}
      <ol className="divide-y divide-line">
        {tracks.map((t) => {
          const value = db.trackScore(t.id);
          return (
            <li key={t.id} className="flex min-h-11 flex-wrap items-center gap-x-3 px-2 py-1.5 transition-colors duration-150 hover:bg-surface">
              <span className="num w-5 shrink-0 text-right text-ink-3">{t.position}</span>
              <span className="min-w-0 flex-1 basis-32 break-words">{t.title}</span>
              {rating
                ? <RatingInput compact value={value} label={`Оцінка пісні ${t.title}`} onChange={(v) => void rateTrack(t.id, v)} />
                : value && <ScoreBadge value={value} size="sm" label={`Ваша оцінка ${fmt(value)}`} />}
            </li>
          );
        })}
      </ol>
      {scores.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm text-ink-2">
          <p className="num">Оцінено {count(scores.length, ["пісню", "пісні", "пісень"])} з {tracks.length}, середня {fmt(average)}</p>
          {value === undefined && <p>Оцініть альбом загалом, щоб пісні вплинули на його бал. Або оцініть 80% пісень, і бал з'явиться сам.</p>}
          {rating && onUseAverage && <Button size="sm" onClick={() => onUseAverage(rounded)}>Поставити альбому {fmt(rounded)}</Button>}
        </div>
      )}
    </div>
  );
}
