import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { albumsById, artistsById, useDb, type Db } from "@/api/db";
import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";
import { count } from "@/lib/format";
import { familyOf, genreFamily, hasTag, OTHER } from "@/lib/genreFamily";
import { ArtistGrid } from "@/pages/Search";
import { Backdrop } from "./Backdrop";
import { AlbumCard } from "./cards";
import { Cover } from "./Cover";
import { Button, EmptyState, Segmented } from "./ui";

const ALBUMS: [string, string, string] = ["альбом", "альбоми", "альбомів"];
const PAGE = 30;

function tally(names: string[]) {
  const n = new Map<string, number>();
  for (const name of names) n.set(name, (n.get(name) ?? 0) + 1);
  return n;
}

/** Групи жанрів людини: за вибраними виконавцями, а якщо їх немає — за оцінками від 3. */
function ownFamilies(db: Db) {
  const picked = db.favouriteArtists.map((id) => genreFamily(artistsById.get(id)!));
  const n = tally(picked.length ? picked : db.ratingsOf(db.me.id).filter((r) => r.score >= 3).map((r) => genreFamily(albumsById.get(r.albumId)!)));
  n.delete(OTHER);
  return n;
}

function Tiles({ families, albums, byRating }: { families: string[]; albums: Map<string, Album[]>; byRating: (a: Album, b: Album) => number }) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
      {families.map((family) => {
        const found = albums.get(family)!;
        const cover = [...found].sort((a, b) => Number(!!b.coverUrl) - Number(!!a.coverUrl) || byRating(a, b))[0];
        return (
          <li key={family}>
            <Link to={`/search?genre=${encodeURIComponent(family)}`} className="pressable group relative isolate flex h-36 w-full flex-col items-start overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface p-4 text-left hover:border-line-strong">
              <Backdrop album={cover} />
              <span className="block text-lg font-semibold leading-tight">{family}</span>
              <span className="num mt-1 block text-sm text-ink-2">{count(found.length, ALBUMS)}</span>
              <span className="absolute -bottom-4 -right-3 block w-20 rotate-12 transition-transform duration-150 ease-out group-hover:-translate-y-1.5 md:w-24"><Cover album={cover} /></span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

const ratedFirst = (db: Db) => (a: Album, b: Album) => db.stats(b.id).count - db.stats(a.id).count || db.stats(b.id).shown - db.stats(a.id).shown;

/** Групи жанрів: спершу ті, які людина вибрала. */
export function GenreTiles() {
  const db = useDb();
  const albums = new Map<string, Album[]>();
  for (const a of db.albums) {
    const family = genreFamily(a);
    albums.set(family, [...(albums.get(family) ?? []), a]);
  }
  const own = ownFamilies(db);
  const all = [...albums.keys()].sort((a, b) => Number(a === OTHER) - Number(b === OTHER) || albums.get(b)!.length - albums.get(a)!.length);
  const mine = all.filter((f) => own.has(f)).sort((a, b) => own.get(b)! - own.get(a)!);
  const rest = all.filter((f) => !own.has(f));
  const byRating = ratedFirst(db);
  return (
    <div className="space-y-10">
      {mine.length > 0 && (
        <section aria-labelledby="own-genres">
          <h2 id="own-genres" className="mb-4 text-xl font-semibold">Ваші жанри</h2>
          <Tiles families={mine} albums={albums} byRating={byRating} />
        </section>
      )}
      {rest.length > 0 && (
        <section aria-labelledby="genres">
          <h2 id="genres" className="mb-4 text-xl font-semibold">{mine.length ? "Інші жанри" : "Почніть із жанру"}</h2>
          <Tiles families={rest} albums={albums} byRating={byRating} />
        </section>
      )}
    </div>
  );
}

/** Один жанр: його піджанри, альбоми й артисти. */
export function GenreAlbums({ family }: { family: string }) {
  const db = useDb();
  const [params, setParams] = useSearchParams();
  const sub = params.get("sub") ?? "";
  const [tab, setTab] = useState<"albums" | "artists">("albums");
  const [shown, setShown] = useState(PAGE);

  const inFamily = db.albums.filter((a) => genreFamily(a) === family);
  const subs = [...tally(inFamily.flatMap((a) => a.tags.map((t) => t.tag).filter((t) => familyOf(t) === family && hasTag(a, t))))].sort((a, b) => b[1] - a[1]);
  const found = inFamily.filter((a) => !sub || hasTag(a, sub)).sort(ratedFirst(db));
  const artists = [...new Set(found.map((a) => a.artistId))].map((id) => artistsById.get(id)!);
  const choose = (next: string) => {
    setShown(PAGE);
    setParams(next ? { genre: family, sub: next } : { genre: family }, { replace: true });
  };
  const chip = (value: string, label: string, n: number) => (
    <li key={value}>
      <button aria-pressed={sub === value} onClick={() => choose(value)}
        className={cn("pressable h-9 rounded-full border px-4 text-sm", sub === value ? "border-accent bg-accent-soft text-ink" : "border-line bg-surface text-ink-2 hover:border-line-strong hover:text-ink")}>
        {label} <span className="num text-ink-3">{n}</span>
      </button>
    </li>
  );

  return (
    <section aria-labelledby="genre">
      <Link to="/search" className="mb-3 inline-flex items-center gap-1.5 text-sm text-ink-2 hover:text-ink"><ArrowLeft size={16} aria-hidden="true" /> Усі жанри</Link>
      <h2 id="genre" className="text-2xl font-semibold">{family}</h2>
      {!inFamily.length ? <EmptyState title="Альбомів цього жанру ще немає">Знайдіть улюблений альбом через пошук, і він з'явиться тут.</EmptyState> : (
        <>
          {subs.length > 1 && <ul aria-label="Піджанри" className="mt-4 flex flex-wrap gap-2">{chip("", "Усі", inFamily.length)}{subs.map(([tag, n]) => chip(tag, tag, n))}</ul>}
          <div className="my-6">
            <Segmented label="Що показати" value={tab} onChange={(v) => { setTab(v); setShown(PAGE); }} options={[
              { value: "albums", label: `Альбоми ${found.length}` }, { value: "artists", label: `Артисти ${artists.length}` }]} />
          </div>
          {tab === "albums" ? (
            <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
              {found.slice(0, shown).map((a) => <AlbumCard key={a.id} album={a} rating={db.stats(a.id).shown} mine={db.myValue(a.id)} />)}
            </div>
          ) : <ArtistGrid artists={artists.slice(0, shown)} />}
          {(tab === "albums" ? found : artists).length > shown && <div className="mt-8 flex justify-center"><Button onClick={() => setShown(shown + PAGE)}>Показати ще</Button></div>}
        </>
      )}
    </section>
  );
}
