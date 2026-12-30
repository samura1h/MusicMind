import { Link } from "react-router-dom";
import { InviteFriend } from "@/components/InviteFriend";
import { albumsById, artistOf, useDb, usersById } from "@/api/db";
import { AlbumCard } from "@/components/cards";
import { DailyAlbum } from "@/components/DailyAlbum";
import { ChooseGenres, RateRound } from "@/components/RateRound";
import { Backdrop } from "@/components/Backdrop";
import { useMyCovers } from "@/components/CoverFan";
import { Cover } from "@/components/Cover";
import { Avatar, ScoreBadge, Section, TextLink } from "@/components/ui";
import { date } from "@/lib/format";

function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "Доброї ночі";
  if (h < 12) return "Доброго ранку";
  if (h < 18) return "Добрий день";
  return "Добрий вечір";
}

export default function Home() {
  const db = useDb();
  const [glow] = useMyCovers();
  const recs = db.recommendations(db.me.id).slice(0, 6);
  const feed = db.feed(db.me.id);
  const trending = db.chart({}).slice(0, 6);

  return (
    <div>
      {glow && <Backdrop key={glow.id} album={glow} page />}
      <h1 className="text-3xl font-semibold md:text-5xl md:leading-[1.05]">{greeting()}, {db.me.displayName}</h1>
      <p className="mt-2 text-ink-2">
        {db.tasteKnown ? "Що більше альбомів ви оціните, то точніші будуть поради." : "Почніть із жанрів, які вам подобаються."}
      </p>

      <div className="mt-8 grid grid-cols-1 gap-10 lg:grid-cols-[1fr_340px]">
        {!db.tasteKnown ? <div className="min-w-0"><ChooseGenres /></div> : <div className="min-w-0">
          <RateRound />
          <DailyAlbum />

          {(recs.length > 0 || db.favouriteArtists.length > 0) && <Section title="Радить MusicMind" action={<TextLink to="/me/taste">Усі рекомендації</TextLink>} className="mt-12">
            {!recs.length && db.favouriteArtists.length > 0 && <p role="status" className="text-sm text-ink-2">Добираємо музику за вашими виконавцями. Поради з'являться за хвилину-дві.</p>}
            <div className="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3">
              {recs.map((r) => (
                <AlbumCard key={r.album.id} album={r.album} rating={db.stats(r.album.id).avg} caption={r.why[0].toUpperCase() + r.why.slice(1)} />
              ))}
            </div>
          </Section>}

          <Section title="Найвище оцінене" action={<TextLink to="/charts">Чарти</TextLink>}>
            <div className="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-6">
              {trending.map(({ album, stats }) => (
                <AlbumCard key={album.id} album={album} rating={stats.avg} />
              ))}
            </div>
          </Section>
        </div>}

        <aside aria-labelledby="feed-title">
          <h2 id="feed-title" className="mb-4 text-xl font-semibold">Оцінки друзів</h2>
          {feed.length > 0 ? (
            <ol className="divide-y divide-line rounded-[var(--radius-md)] border border-line bg-surface">
              {feed.map((item, i) => {
                const user = usersById.get(item.userId)!;
                const album = albumsById.get(item.albumId)!;
                return (
                  <li key={i} className="flex gap-3 p-4">
                    <Avatar user={user} size={28} />
                    <div className="min-w-0 flex-1 text-sm">
                      <p className="text-ink-2">
                        <Link to={`/u/${user.username}`} className="font-medium text-ink hover:underline">{user.displayName}</Link>
                        <span className="text-ink-3"> · {item.kind === "review" ? "рецензія" : "оцінка"}</span>
                      </p>
                      <Link to={`/album/${album.id}`} className="mt-0.5 block truncate font-medium hover:text-accent">{album.title}</Link>
                      <p className="truncate text-ink-3">{artistOf(album).name} · {date(item.date)}</p>
                    </div>
                    <Link to={`/album/${album.id}`} className="w-11 shrink-0"><Cover album={album} /></Link>
                    <span className="self-start"><ScoreBadge value={item.score} size="sm" /></span>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="text-sm text-ink-2">Підпишіться на друга, і тут з'являться його оцінки й рецензії.</p>
          )}
          {db.signedIn && <div className="mt-6"><InviteFriend /></div>}
        </aside>
      </div>
    </div>
  );
}
