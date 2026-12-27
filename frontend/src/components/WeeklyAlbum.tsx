import { Link } from "react-router-dom";
import { MessageCircle } from "lucide-react";
import { artistOf, useDb } from "@/api/db";
import { count, score as fmt, year } from "@/lib/format";
import { QuickRate } from "./AlbumRating";
import { Backdrop } from "./Backdrop";
import { Cover } from "./Cover";
import { Avatar, ScoreBadge, TextLink } from "./ui";

/** Альбом тижня за жанрами людини: оцінити й побачити оцінки друзів. */
export function WeeklyAlbum() {
  const db = useDb();
  const album = db.weekly;
  if (!album) return null;
  const friends = db.ratings.filter((r) => r.albumId === album.id && db.following.includes(r.userId)).slice(0, 5);
  const reviews = db.reviews.filter((r) => r.albumId === album.id).length;
  return (
    <section aria-labelledby="weekly" className="relative isolate mt-12 rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:p-6">
      <Backdrop album={album} />
      <h2 id="weekly" className="text-xl font-semibold">Альбом тижня</h2>
      <p className="mt-1 text-sm text-ink-2">
        {db.weeklyIsPersonal ? "Дібрано для вас за вашими жанрами. Новий альбом щопонеділка."
          : db.signedIn ? <><TextLink to="/me/artists">Виберіть жанри й виконавців</TextLink>, і альбом тижня буде дібрано саме для вас.</>
          : "Увійдіть і виберіть жанри, щоб мати власний альбом тижня."}
      </p>
      <div className="mt-5 flex flex-col gap-5 sm:flex-row sm:items-center">
        <Link to={`/album/${album.id}`} tabIndex={-1} aria-hidden="true" className="w-32 shrink-0 md:w-40"><Cover album={album} /></Link>
        <div className="min-w-0 flex-1">
          <Link to={`/album/${album.id}`} className="line-clamp-2 text-2xl font-semibold leading-tight hover:text-accent">{album.title}</Link>
          <p className="mt-1 truncate text-ink-2"><Link to={`/artist/${album.artistId}`} className="hover:text-ink">{artistOf(album).name}</Link> · <span className="num">{year(album.year)}</span></p>
          <div className="mt-4"><QuickRate album={album} /></div>
          {friends.length > 0 && (
            <ul className="mt-4 flex flex-wrap gap-3" aria-label="Оцінки друзів">
              {friends.map((r) => {
                const user = db.users.find((u) => u.id === r.userId)!;
                return <li key={r.id}><Link to={`/u/${user.username}`} title={user.displayName} aria-label={`${user.displayName}: ${fmt(r.score)}`} className="flex items-center gap-1.5"><Avatar user={user} size={24} /><ScoreBadge value={r.score} size="sm" /></Link></li>;
              })}
            </ul>
          )}
          <Link to={`/album/${album.id}`} className="mt-4 inline-flex h-8 items-center gap-2 text-sm text-ink-2 hover:text-ink">
            <MessageCircle size={16} aria-hidden="true" /> {reviews ? `Обговорення: ${count(reviews, ["рецензія", "рецензії", "рецензій"])}` : "Почати обговорення"}
          </Link>
        </div>
      </div>
    </section>
  );
}
