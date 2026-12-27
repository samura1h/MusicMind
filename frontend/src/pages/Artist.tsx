import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "@/api/client";
import { artistsById, useDb } from "@/api/db";
import { QuickRate } from "@/components/AlbumRating";
import { Backdrop } from "@/components/Backdrop";
import { AlbumCard } from "@/components/cards";
import { PhotoPicker } from "@/components/PhotoPicker";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { HeartButton } from "@/components/HeartButton";
import { compact, count } from "@/lib/format";
import { useApp } from "@/store/app";
import NotFound from "./NotFound";

const countries: Record<string, string> = { GB: "Велика Британія", US: "США", IS: "Ісландія", IE: "Ірландія", FR: "Франція", UA: "Україна", AU: "Австралія", CA: "Канада" };

export default function ArtistPage() {
  const { id = "" } = useParams();
  const db = useDb();
  const artist = artistsById.get(id);
  const known = !!artist;
  const reload = useApp((s) => s.reload);
  const [searching, setSearching] = useState(false);

  // Решту дискографії сервер добирає з Deezer, коли сторінку відкривають уперше
  useEffect(() => {
    if (!known || !db.signedIn) return;
    let active = true;
    setSearching(true);
    api<{ added: number }>(`/artists/${id}/albums`, "POST")
      .then(({ added }) => (added ? reload() : undefined))
      .catch(() => undefined)
      .finally(() => { if (active) setSearching(false); });
    return () => { active = false; };
  }, [id, known, db.signedIn, reload]);

  if (!artist) return <NotFound />;
  const discography = db.albumsOf(artist.id);
  const similar = artist.similar
    .map((s) => ({ ...s, artist: artistsById.get(s.artistId)! }))
    .sort((a, b) => b.match - a.match);

  // Світло шапки: фото гурту, а без нього — найвідоміший на сайті альбом
  const best = [...discography].sort((a, b) => db.stats(b.id).count - db.stats(a.id).count)[0];
  const light = artist.imageUrl ?? best?.coverUrl;
  const mine = discography.filter((a) => db.myScore(a.id) !== undefined).length;

  return (
    <div>
      {light && <Backdrop key={light} album={{ coverUrl: light, palette: best?.palette ?? [] }} page />}
      <div className="flex flex-col-reverse items-start justify-between gap-6 md:flex-row md:items-center md:gap-8">
      <div className="min-w-0 flex-1">
      <p className="text-sm text-ink-2">
        {artist.type === "group" ? "Гурт" : "Виконавець"}
        {artist.country && <> · {countries[artist.country] ?? artist.country}</>}
        {artist.beginYear && <> · з <span className="num">{artist.beginYear}</span></>}
      </p>
      <h1 className="mt-1 text-4xl font-semibold md:text-6xl md:leading-[1.02]">{artist.name}</h1>
      {artist.lastfmListeners > 0 && <p className="num mt-3 text-ink-2">{compact(artist.lastfmListeners)} слухачів на Last.fm</p>}
      <ul className="mt-4 flex flex-wrap gap-2" aria-label="Жанри">
        {artist.tags.map((t) => (
          <li key={t.tag}><Link to={`/charts?genre=${encodeURIComponent(t.tag)}`} className="inline-flex h-8 items-center rounded-full bg-ink/10 px-3 text-sm text-ink hover:bg-ink/20">{t.tag}</Link></li>
        ))}
      </ul>
      <div className="mt-6"><HeartButton artist={artist} label /></div>
      {db.signedIn && discography.length > 0 && (
        <div className="mt-8 max-w-md">
          <p className="num font-medium">{mine === discography.length ? "Ви оцінили всю дискографію" : `Ви оцінили ${mine} з ${count(discography.length, ["альбому", "альбомів", "альбомів"])}`}</p>
          <div className="mt-2 flex gap-1" aria-hidden="true">
            {discography.map((a, i) => <span key={a.id} className={`h-2 flex-1 rounded-full transition-colors duration-150 ${i < mine ? "bg-accent" : "bg-ink/15"}`} />)}
          </div>
        </div>
      )}
      {db.me.role !== "user" && <PhotoPicker artist={artist} />}
      </div>
      <div className="w-32 shrink-0 md:w-72"><ArtistPhoto key={artist.imageUrl} artist={artist} priority className="rounded-[var(--radius-lg)]" /></div>
      </div>

      <div className="mt-12 grid grid-cols-1 gap-12 lg:grid-cols-[1fr_300px]">
        <section aria-labelledby="disco">
          <h2 id="disco" className="mb-2 text-xl font-semibold">Дискографія <span className="num font-normal text-ink-3">{discography.length}</span></h2>
          <p role="status" className="mb-4 text-sm text-ink-3">
            {searching ? "Шукаємо інші альбоми…"
              : db.signedIn ? "Студійні альбоми. Концертні записи не додаються."
              : "Увійдіть, щоб сайт додав решту альбомів."}
          </p>
          <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3">
            {discography.map((a) => {
              const s = db.stats(a.id);
              return (
                <div key={a.id} className="min-w-0">
                  <AlbumCard album={a} rating={s.count > 0 ? s.shown : undefined} />
                  <div className="mt-2"><QuickRate album={a} /></div>
                </div>
              );
            })}
          </div>
        </section>
        <aside aria-labelledby="sim">
          <h2 id="sim" className="mb-4 text-xl font-semibold">Схожі артисти</h2>
          <ul className="space-y-3">
            {similar.map((s) => {
              return (
                <li key={s.artistId} className="flex items-center gap-3">
                  <Link to={`/artist/${s.artistId}`} className="w-12 shrink-0" tabIndex={-1} aria-hidden="true"><ArtistPhoto artist={s.artist} /></Link>
                  <Link to={`/artist/${s.artistId}`} className="min-w-0 flex-1 truncate font-medium hover:text-accent">{s.artist.name}</Link>
                  <span className="num text-sm text-ink-3" title="Схожість артистів">{Math.round(s.match * 100)}%</span>
                  <HeartButton artist={s.artist} />
                </li>
              );
            })}
          </ul>
        </aside>
      </div>
    </div>
  );
}
