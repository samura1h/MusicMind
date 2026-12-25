import { useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { useApp } from "@/store/app";
import { score as fmt } from "@/lib/format";
import { RatingInput } from "./RatingInput";
import { useToast } from "./ui";

/** Зберігає оцінку альбому; перед зняттям оцінки попереджає, що зникне й рецензія. */
export function useRate(albumId: string) {
  const db = useDb();
  const setScore = useApp((s) => s.setScore);
  const toast = useToast();
  return async (value: number | null) => {
    const reviewed = db.reviewsOf(albumId).some((r) => r.userId === db.me.id);
    if (value === null && reviewed && !window.confirm("Разом з оцінкою зникне ваша рецензія. Прибрати?")) return false;
    if (!(await setScore(albumId, value))) return false;
    toast(value ? `Оцінку ${fmt(value)} збережено` : "Оцінку прибрано");
    return true;
  };
}

/** Головний блок оцінювання: підсумковий бал плиткою, шкала і з чого цей бал склався. */
export function AlbumRating({ album, onRate, onPreview }: {
  album: Album; onRate: (value: number | null) => void; onPreview?: (value: number | null) => void;
}) {
  const db = useDb();
  const mine = db.myScore(album.id);
  const total = db.myValue(album.id);
  const songs = album.tracks.map((t) => db.trackScore(t.id)).filter((s): s is number => s !== undefined);
  const all = db.ratingsOf(db.me.id);
  const place = total === undefined ? 0 : 1 + all.filter((r) => r.score > total + 0.001).length;

  return (
    <div>
      <RatingInput value={mine} total={total} label="Альбом загалом" onChange={onRate} onPreview={onPreview} />
      <p className="num mt-3 min-h-[1.5em] text-sm text-ink-2">
        {mine === undefined || total === undefined ? (
          "Натисніть на поділку: чим вища, тим більше сподобалось."
        ) : (
          <>
            {songs.length > 0 && <>Альбом {fmt(mine)} + пісні {fmt(songs.reduce((a, b) => a + b, 0) / songs.length)} ({songs.length} з {album.tracks.length}). </>}
            {all.length > 1 && <>{place} місце з {all.length} серед ваших альбомів.</>}
          </>
        )}
      </p>
    </div>
  );
}

/** Маленька шкала під обкладинкою чи в рядку чарту: оцінити, не відкриваючи альбом. */
export function QuickRate({ album }: { album: Album }) {
  const db = useDb();
  const rate = useRate(album.id);
  return <RatingInput compact value={db.myScore(album.id)} total={db.myValue(album.id)} label={`Ваша оцінка альбому ${album.title}`} onChange={(v) => void rate(v)} />;
}
