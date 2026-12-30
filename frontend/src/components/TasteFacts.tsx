import { useState, type ReactNode } from "react";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { albumsById, artistOf, artistsById, useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { count, decimal, num } from "@/lib/format";
import { genreFamily, OTHER } from "@/lib/genreFamily";
import { ArtistPhoto } from "./ArtistPhoto";
import { Cover } from "./Cover";
import { Button } from "./ui";

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
const ALBUMS: [string, string, string] = ["альбом", "альбоми", "альбомів"];
const ENOUGH = 3; // з меншої кількості оцінок висновків не робимо

function group<T>(rows: T[], key: (row: T) => string) {
  const result = new Map<string, T[]>();
  for (const row of rows) {
    const k = key(row);
    const same = result.get(k);
    if (same) same.push(row);
    else result.set(k, [row]);
  }
  return [...result];
}

const AlbumLink = ({ album }: { album: Album }) => (
  <Link to={`/album/${album.id}`} className="font-medium text-ink hover:text-accent">{album.title}</Link>
);

/** Один бік порівняння років: обкладинка, під нею рік, назва й виконавець. */
const YearCover = ({ album }: { album: Album }) => (
  <Link to={`/album/${album.id}`} className="group w-28 min-w-0 shrink sm:w-36">
    <Cover album={album} />
    <span className="num mt-3 block text-xl font-semibold">{album.year}</span>
    <span className="block truncate text-sm font-medium group-hover:text-accent" title={album.title}>{album.title}</span>
    <span className="block truncate text-sm text-ink-2" title={artistOf(album).name}>{artistOf(album).name}</span>
  </Link>
);

/** Факт із великим числом; фото або обкладинка ліворуч, якщо є. */
const BigFact = ({ art, value, children }: { art?: ReactNode; value: string; children: ReactNode }) => (
  <div className="flex items-center gap-5">
    {art && <div className="w-28 shrink-0 sm:w-36">{art}</div>}
    <div className="min-w-0">
      <p className="num text-4xl font-semibold text-accent">{value}</p>
      <p className="mt-2 text-ink-2">{children}</p>
    </div>
  </div>
);

interface Fact { title: string; body: ReactNode }

/** Один факт за раз; решту гортає кнопка. */
function FactCard({ facts }: { facts: Fact[] }) {
  const [at, setAt] = useState(0);
  const n = at % facts.length;
  return (
    <section aria-labelledby="facts" className="flex flex-col rounded-[var(--radius-lg)] border border-line bg-surface p-5">
      <div className="flex min-h-8 items-center justify-between gap-3">
        <h2 id="facts" className="text-lg font-semibold">Цікавий факт</h2>
        {facts.length > 1 && <Button size="sm" onClick={() => setAt(n + 1)}>Інший факт <ArrowRight size={15} aria-hidden="true" /></Button>}
      </div>
      <div aria-live="polite" className="flex flex-1 flex-col">
        <p className="mt-1 text-sm text-ink-2">{facts[n].title}</p>
        <div key={n} className="my-auto py-5 transition-opacity duration-200 starting:opacity-0">{facts[n].body}</div>
      </div>
    </section>
  );
}

/** Скільки людина оцінила, у яких жанрах, і що в її оцінках незвичного. */
export function TasteFacts() {
  const db = useDb();
  const rated = db.ratingsOf(db.me.id).map((r) => ({ album: albumsById.get(r.albumId)!, score: r.score, date: r.date }));
  if (!rated.length) return null;

  const others = new Map(group(db.ratings.filter((r) => r.userId !== db.me.id), (r) => r.albumId)
    .map(([id, rows]) => [id, rows.map((r) => r.score)]));
  const artists = group(rated, (r) => r.album.artistId).sort((a, b) => b[1].length - a[1].length);
  const genres = group(rated, (r) => genreFamily(r.album))
    .map(([name, rows]) => ({ name, n: rows.length, avg: mean(rows.map((r) => r.score)) }))
    .sort((a, b) => Number(a.name === OTHER) - Number(b.name === OTHER) || b.n - a.n);
  const most = Math.max(...genres.map((g) => g.n));

  const tiles: [string, number][] = [
    ["Альбомів оцінено", rated.length],
    ["Пісень оцінено", db.trackRatingsCount],
    ["Рецензій", db.reviewsBy(db.me.id).length],
    ["Різних артистів", artists.length],
    ["Найвищих оцінок (5)", rated.filter((r) => db.myScore(r.album.id) === 5).length],
  ];

  const facts: Fact[] = [];
  const dated = rated.filter((r) => r.album.year).sort((a, b) => a.album.year - b.album.year);
  if (dated.length > 1 && dated[0].album.year !== dated[dated.length - 1].album.year) {
    const old = dated[0].album, fresh = dated[dated.length - 1].album;
    facts.push({ title: "Найстаріший і найновіший альбоми, які ви оцінили", body: (
      <div className="flex items-start justify-center gap-3 sm:gap-5">
        <YearCover album={old} />
        <p className="flex h-28 min-w-0 flex-1 items-center gap-2 text-center sm:h-36">
          <span className="h-px flex-1 bg-line-strong" aria-hidden="true" />
          <span className="num shrink-0 font-semibold text-accent">{count(fresh.year - old.year, ["рік", "роки", "років"])}</span>
          <span className="h-px flex-1 bg-line-strong" aria-hidden="true" />
        </p>
        <YearCover album={fresh} />
      </div>
    ) });
  }
  const loved = genres.filter((g) => g.n >= ENOUGH && g.name !== OTHER).sort((a, b) => b.avg - a.avg);
  if (loved.length > 1) {
    const best = loved[0], worst = loved[loved.length - 1];
    facts.push({ title: "Найщедріші ви до жанру", body: <BigFact value={decimal(best.avg, 1)}>
      <b className="font-medium text-ink">{best.name}</b>: така ваша середня оцінка. Найсуворіші до жанру {worst.name}: {decimal(worst.avg, 1)}.</BigFact> });
  }
  const [artistId, theirs] = artists[0];
  if (theirs.length > 1) {
    const artist = artistsById.get(artistId)!;
    facts.push({ title: "Найчастіше оцінюєте", body: <BigFact art={<ArtistPhoto artist={artist} />} value={count(theirs.length, ALBUMS)}>
      <Link to={`/artist/${artistId}`} className="font-medium text-ink hover:text-accent">{artist.name}</Link>, у середньому {decimal(mean(theirs.map((r) => r.score)), 1)}.</BigFact> });
  }
  const compared = rated.filter((r) => (others.get(r.album.id)?.length ?? 0) >= ENOUGH)
    .map((r) => ({ ...r, crowd: mean(others.get(r.album.id)!) }));
  if (compared.length >= ENOUGH) {
    const gap = mean(compared.map((r) => r.score - r.crowd));
    const common = count(compared.length, ["спільний альбом", "спільні альбоми", "спільних альбомів"]);
    facts.push({ title: "Порівняно з іншими", body: Math.abs(gap) < 0.1
      ? <BigFact value="Нарівні">Ви оцінюєте так само, як решта ({common}).</BigFact>
      : <BigFact value={`${gap > 0 ? "+" : "−"}${decimal(Math.abs(gap), 1)}`}>На стільки балів ви {gap > 0 ? "добріші" : "суворіші"} за інших ({common}).</BigFact> });
  }
  const odd = compared.sort((a, b) => Math.abs(b.score - b.crowd) - Math.abs(a.score - a.crowd))[0];
  if (odd && Math.abs(odd.score - odd.crowd) >= 0.5) {
    facts.push({ title: "Найбільше розходитесь з іншими", body: <BigFact art={<Cover album={odd.album} />} value={decimal(odd.score, 1)}>
      <AlbumLink album={odd.album} />: така ваша оцінка, а в інших {decimal(odd.crowd, 1)}.</BigFact> });
  }

  return (
    <div className="mb-6 space-y-6">
      <dl aria-label="Мої оцінки в цифрах" className="grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-lg)] border border-line bg-line sm:grid-cols-3 lg:grid-cols-5">
        {tiles.map(([label, value]) => (
          <div key={label} className="flex flex-col justify-center bg-surface p-5 last:col-span-2 sm:last:col-span-2 lg:last:col-span-1">
            <dt className="text-sm text-ink-2">{label}</dt>
            <dd className="num mt-1 text-2xl font-semibold md:text-[28px]">{num(value)}</dd>
          </div>
        ))}
      </dl>
      <div className={facts.length ? "grid grid-cols-1 gap-6 lg:grid-cols-2" : ""}>
        <section aria-labelledby="by-genre" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <h2 id="by-genre" className="text-lg font-semibold">Оцінки за жанрами</h2>
          <p className="mt-1 text-sm text-ink-2">Скільки альбомів ви оцінили і яка середня оцінка. Кожен альбом рахуємо раз, за його основним жанром.</p>
          <ul className="mt-5 space-y-2.5">
            {genres.map((g, i) => (
              <li key={g.name} className="grid grid-cols-[7.5rem_1fr_2rem_4rem] items-center gap-3 text-sm">
                <span className="truncate text-ink-2" title={g.name}>{g.name}</span>
                <span className="h-2.5 rounded-full bg-raised" aria-hidden="true">
                  <span className={`block h-full rounded-full ${i === 0 ? "bg-accent" : "bg-series-2/80"}`} style={{ width: `${(g.n / most) * 100}%` }} />
                </span>
                <span className="num text-right font-semibold">{g.n}</span>
                <span className="num text-right text-ink-2">сер. {decimal(g.avg, 1)}</span>
              </li>
            ))}
          </ul>
        </section>
        {facts.length > 0 && <FactCard facts={facts} />}
      </div>
    </div>
  );
}
