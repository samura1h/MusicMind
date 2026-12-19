import { Link } from "react-router-dom";
import { Headphones, SkipForward } from "lucide-react";
import { albumsById, artistOf, useDb, usersById } from "@/api/db";
import { useApp } from "@/store/app";
import { AlbumCard } from "@/components/cards";
import { Playable } from "@/components/Player";
import { Cover } from "@/components/Cover";
import { Avatar, Button, EmptyState, ScoreBadge, Section, TextLink, useToast } from "@/components/ui";
import { RatingInput } from "@/components/RatingInput";
import { count, date } from "@/lib/format";

function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "Доброї ночі";
  if (h < 12) return "Доброго ранку";
  if (h < 18) return "Добрий день";
  return "Добрий вечір";
}

export default function Home() {
  const db = useDb();
  const setScore = useApp((s) => s.setScore);
  const toast = useToast();
  const { skipped, skip, restoreSkipped } = useApp();

  const rated = new Set(db.ratingsOf(db.me.id).map((r) => r.albumId));
  const toRate = db.listensOf(db.me.id).filter((l) => !rated.has(l.albumId)).sort((a, b) => b.plays - a.plays);
  const next = toRate.find((l) => !skipped.includes(l.albumId));
  const recs = db.recommendations(db.me.id).slice(0, 6);
  const feed = db.feed(db.me.id);
  const trending = db.chart({}).slice(0, 6);

  return (
    <div>
      <h1 className="text-3xl font-semibold md:text-[40px] md:leading-[1.1]">{greeting()}, {db.me.displayName}</h1>
      <p className="mt-2 text-ink-2">
        У вашій історії {count(toRate.length, ["альбом", "альбоми", "альбомів"])} без оцінки.{" "}
        {toRate.length > 0 && "Почнімо з того, що ви слухали найчастіше."}
      </p>

      <div className="mt-8 grid grid-cols-1 gap-10 lg:grid-cols-[1fr_340px]">
        <div className="min-w-0">
          {next ? (
            <NextToRate
              key={next.albumId}
              onSkip={() => skip(next.albumId)}
              albumId={next.albumId}
              plays={next.plays}
              onRate={async (v) => {
                if ((await setScore(next.albumId, v)) && v) toast(`Оцінку ${String(v).replace(".", ",")} збережено`);
              }}
            />
          ) : toRate.length > 0 ? (
            <EmptyState icon={<Headphones size={22} />} title="Ви пропустили всі альбоми з історії" action={<Button size="sm" onClick={restoreSkipped}>Показати пропущені</Button>} />
          ) : (
            <EmptyState icon={<Headphones size={22} />} title="Усе з історії оцінено">
              Нові альбоми з'являться тут після наступного імпорту зі Spotify чи Last.fm.
            </EmptyState>
          )}

          <Section title="Радить MusicMind" action={<TextLink to="/me/taste">Усі рекомендації</TextLink>} className="mt-12">
            <div className="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3">
              {recs.map((r) => (
                <AlbumCard key={r.album.id} album={r.album} rating={db.stats(r.album.id).shown} caption={r.why[0].toUpperCase() + r.why.slice(1)} />
              ))}
            </div>
          </Section>

          <Section title="Найвище оцінене" action={<TextLink to="/charts">Чарти</TextLink>}>
            <div className="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-6">
              {trending.map(({ album, stats }) => (
                <AlbumCard key={album.id} album={album} rating={stats.shown} />
              ))}
            </div>
          </Section>
        </div>

        <aside aria-labelledby="feed-title">
          <h2 id="feed-title" className="mb-4 text-xl font-semibold">Що слухають друзі</h2>
          {feed.length === 0 ? (
            <EmptyState icon={<Headphones size={22} />} title="Тут поки тихо">Підпишіться на людей зі схожим смаком — їхні оцінки з'являться тут.</EmptyState>
          ) : (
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
          )}
        </aside>
      </div>
    </div>
  );
}

function NextToRate({ albumId, plays, onRate, onSkip }: { albumId: string; plays: number; onRate: (v: number | null) => void; onSkip: () => void }) {
  const album = albumsById.get(albumId)!;
  return (
    <section aria-labelledby="next-title" className="grid grid-cols-1 gap-6 rounded-[var(--radius-lg)] border border-line bg-surface p-5 sm:grid-cols-[180px_1fr] md:p-6">
      <Playable album={album} className="max-w-[200px] self-start sm:max-w-none"><Link to={`/album/${album.id}`} className="block"><Cover album={album} priority /></Link></Playable>
      <div className="flex min-w-0 flex-col">
        <p className="num text-sm text-ink-3">{count(plays, ["прослуховування", "прослуховування", "прослуховувань"])} в історії</p>
        <h2 id="next-title" className="mt-1 text-2xl font-semibold"><Link to={`/album/${album.id}`} className="hover:text-accent">{album.title}</Link></h2>
        <p className="text-ink-2">
          <Link to={`/artist/${album.artistId}`} className="hover:text-ink">{artistOf(album).name}</Link> · <span className="num">{album.year}</span>{album.tags[0] && ` · ${album.tags[0].tag}`}
        </p>
        <div className="mt-auto pt-6"><RatingInput onChange={onRate} label="Як вам цей альбом?" /></div>
        <div className="mt-4 flex gap-2">
          <Button size="sm" onClick={onSkip}><SkipForward size={15} aria-hidden="true" /> Пропустити</Button>
          <Link to={`/album/${album.id}`}><Button size="sm" variant="ghost">Відкрити сторінку альбому</Button></Link>
        </div>
      </div>
    </section>
  );
}
