import { Link, useParams } from "react-router-dom";
import { artistsById, useDb } from "@/api/db";
import { AlbumRow } from "@/components/cards";
import { Cover } from "@/components/Cover";
import { ScoreBadge } from "@/components/ui";
import { compact, count } from "@/lib/format";
import NotFound from "./NotFound";

const countries: Record<string, string> = { GB: "Велика Британія", US: "США", IS: "Ісландія", IE: "Ірландія", FR: "Франція", UA: "Україна", AU: "Австралія", CA: "Канада" };

export default function ArtistPage() {
  const { id = "" } = useParams();
  const db = useDb();
  const artist = artistsById.get(id);
  if (!artist) return <NotFound />;
  const discography = db.albumsOf(artist.id);
  const similar = artist.similar
    .map((s) => ({ ...s, artist: artistsById.get(s.artistId)! }))
    .sort((a, b) => b.match - a.match);

  return (
    <div>
      <p className="text-sm text-ink-2">
        {artist.type === "group" ? "Гурт" : "Виконавець"}
        {artist.country && <> · {countries[artist.country] ?? artist.country}</>}
        {artist.beginYear && <> · з <span className="num">{artist.beginYear}</span></>}
      </p>
      <h1 className="mt-1 text-4xl font-semibold md:text-6xl md:leading-[1.02]">{artist.name}</h1>
      <p className="num mt-3 text-ink-2">{compact(artist.lastfmListeners)} слухачів на Last.fm</p>
      <ul className="mt-4 flex flex-wrap gap-2" aria-label="Жанри">
        {artist.tags.map((t) => (
          <li key={t.tag}><Link to={`/charts?genre=${encodeURIComponent(t.tag)}`} className="inline-flex h-7 items-center rounded-full border border-line px-3 text-sm text-ink-2 hover:text-ink">{t.tag}</Link></li>
        ))}
      </ul>

      <div className="mt-12 grid grid-cols-1 gap-12 lg:grid-cols-[1fr_300px]">
        <section aria-labelledby="disco">
          <h2 id="disco" className="mb-2 text-xl font-semibold">Дискографія <span className="num font-normal text-ink-3">{discography.length}</span></h2>
          <p className="mb-4 text-sm text-ink-3">Тут альбоми, які вже є в каталозі. Інші знайдіть через пошук: відкритий альбом з Apple Music одразу з’явиться тут.</p>
          <div className="divide-y divide-line">
            {discography.map((a) => {
              const s = db.stats(a.id);
              return (
                <AlbumRow key={a.id} album={a} right={
                  <div className="flex items-center gap-3 text-right">
                    <span className="num hidden text-sm text-ink-3 sm:block">{count(s.count, ["оцінка", "оцінки", "оцінок"])}</span>
                    <ScoreBadge value={s.shown} size="sm" />
                  </div>
                } />
              );
            })}
          </div>
        </section>
        <aside aria-labelledby="sim">
          <h2 id="sim" className="mb-4 text-xl font-semibold">Схожі артисти</h2>
          <ul className="space-y-3">
            {similar.map((s) => {
              const first = db.albumsOf(s.artist.id)[0];
              return (
                <li key={s.artistId} className="flex items-center gap-3">
                  {first && <Link to={`/artist/${s.artistId}`} className="w-11 shrink-0" tabIndex={-1} aria-hidden="true"><Cover album={first} /></Link>}
                  <Link to={`/artist/${s.artistId}`} className="min-w-0 flex-1 truncate font-medium hover:text-accent">{s.artist.name}</Link>
                  <span className="num text-sm text-ink-3" title="Збіг за Last.fm">{Math.round(s.match * 100)}%</span>
                </li>
              );
            })}
          </ul>
        </aside>
      </div>
    </div>
  );
}
