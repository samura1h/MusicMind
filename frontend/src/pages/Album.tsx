import { useState, useEffect } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { Bookmark, BookmarkCheck, ExternalLink, PenLine } from "lucide-react";
import { albumsById, artistOf, useDb } from "@/api/db";
import { useDetails } from "@/api/details";
import { useApp } from "@/store/app";
import { AlbumRating, QuickRate, useRate } from "@/components/AlbumRating";
import { AlbumTools, Editions } from "@/components/Editions";
import { RatingHistory } from "@/components/RatingHistory";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { Backdrop } from "@/components/Backdrop";
import { Sleeve } from "@/components/Sleeve";
import { AddToList } from "@/components/AddToList";
import { TrackRatings, TracksToggle } from "@/components/TrackRatings";
import { Waveform } from "@/components/Waveform";
import { AlbumCard, ReviewCard } from "@/components/cards";
import { resolveSpotify } from "@/components/Player";
import { Button, EmptyState, Label, ScoreBadge, Segmented, Skeleton, Textarea, useToast } from "@/components/ui";
import { cosine, tagsToVector } from "@/lib/model";
import { count, decimal, year } from "@/lib/format";
import NotFound from "./NotFound";

export default function AlbumPage() {
  const { id = "" } = useParams();
  const db = useDb();
  const main = db.mainOf(id);
  if (main) return <Navigate to={`/album/${main}`} replace />; // старе посилання на видання
  if (!albumsById.has(id)) return <NotFound />;
  return <AlbumView key={id} albumId={id} />;
}

function AlbumView({ albumId }: { albumId: string }) {
  const db = useDb();
  const album = albumsById.get(albumId)!;
  const artist = artistOf(album);
  const stats = db.stats(album.id);
  const mine = db.myScore(album.id);
  const { saveReview, toggleWant } = useApp();
  const want = useApp((s) => s.wantToListen.includes(album.id));
  const toast = useToast();
  const canResolve = !album.spotifyId && Boolean(db.integrations.spotify.connected);

  // Плеєр на сторінці: альбоми з Apple Music отримують посилання на Spotify при першому відкритті
  useEffect(() => { if (canResolve) void resolveSpotify(albumId); }, [albumId, canResolve]);

  const [sort, setSort] = useState<"popular" | "new">("popular");
  const [songs, setSongs] = useState(true); // тут шкали пісень відкриті одразу, на головній — за кнопкою
  const [preview, setPreview] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);
  const details = useDetails(album.id);
  const myReview = details?.reviews.find((r) => r.userId === db.me.id);
  const [text, setDraft] = useState<string | null>(null); // null — ще не змінювали
  const draft = text ?? myReview?.body ?? "";

  const reviews = [...(details?.reviews ?? [])]
    .sort((a, b) => (sort === "popular" ? b.likes - a.likes : b.date.localeCompare(a.date)));

  const similar = db.albums
    .filter((a) => a.id !== album.id)
    .map((a) => ({ a, s: cosine(tagsToVector(album.tags), tagsToVector(a.tags)) }))
    .sort((x, y) => y.s - x.s)
    .map(({ a }) => a);
  // Далі пропонуємо те, чого людина ще не оцінила: спершу цього артиста, потім схоже за жанром
  const open = (a: { id: string }) => db.myScore(a.id) === undefined;
  const next = [...new Set([
    ...db.albumsOf(artist.id).filter((a) => a.id !== album.id && open(a)).sort((a, b) => db.stats(b.id).count - db.stats(a.id).count).slice(0, 3),
    ...similar.filter(open),
  ])].slice(0, 5);

  const spotifyUrl = album.spotifyId
    ? `https://open.spotify.com/album/${album.spotifyId}`
    : `https://open.spotify.com/search/${encodeURIComponent(`${artist.name} ${album.title}`)}`;

  const rate = useRate(album.id);

  const submitReview = async () => {
    if (!mine) return toast("Спершу поставте оцінку — рецензія прив'язана до неї");
    if (draft.trim().length < 20) return toast("Рецензія має бути хоча б 20 символів");
    if (!(await saveReview(album.id, draft.trim(), myReview?.id))) return;
    setWriting(false);
    setDraft(null);
    toast(myReview ? "Рецензію оновлено" : "Рецензію опубліковано");
  };

  return (
    <div>
      <Backdrop album={album} page />

      <div className="grid grid-cols-1 gap-8 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] md:gap-8">
        <Sleeve album={album} value={preview ?? db.myValue(album.id)} className="max-w-[230px] md:max-w-none" />

        <div className="flex min-w-0 flex-col">
          <p className="text-sm text-ink-2">
            Альбом · <span className="num">{year(album.year)}</span>
            {album.trackCount > 0 && <> · {count(album.trackCount, ["трек", "треки", "треків"])}</>}
          </p>
          <h1 className="mt-1 break-words text-3xl font-semibold md:text-5xl md:leading-[1.05]">{album.title}</h1>
          <Link to={`/artist/${artist.id}`} className="mt-3 flex w-fit items-center gap-3 text-lg font-medium text-ink-2 hover:text-accent"><span className="w-9 shrink-0"><ArtistPhoto artist={artist} /></span>{artist.name}</Link>

          <ul className="mt-4 flex flex-wrap gap-2" aria-label="Жанри">
            {album.tags.slice(0, 4).map((t) => (
              <li key={t.tag}>
                <Link to={`/charts?genre=${encodeURIComponent(t.tag)}`} className="inline-flex h-8 items-center rounded-full bg-ink/10 px-3 text-sm text-ink hover:bg-ink/20">
                  {t.tag}
                </Link>
              </li>
            ))}
          </ul>

          <div className="mt-8"><AlbumRating album={album} onRate={(v) => void rate(v)} onPreview={setPreview} /></div>
          {details && <RatingHistory albumId={album.id} before={details.history} />}

          <div className="mt-5 flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => setWriting((w) => !w)} aria-expanded={writing}>
              <PenLine size={17} aria-hidden="true" /> {myReview ? "Редагувати рецензію" : "Написати рецензію"}
            </Button>
            <Button onClick={() => { toggleWant(album.id); toast(want ? "Прибрано зі «Хочу послухати»" : "Додано до «Хочу послухати»"); }} aria-pressed={want}>
              {want ? <BookmarkCheck size={17} className="text-accent" /> : <Bookmark size={17} />} Хочу послухати
            </Button>
            <AddToList albumId={album.id} />
          </div>
        </div>
      </div>

      {writing && (
        <section aria-label="Ваша рецензія" className="mt-8 max-w-3xl rounded-[var(--radius-lg)] border border-line bg-surface p-5 transition-[opacity,transform] duration-200 starting:-translate-y-1 starting:opacity-0">
          <Label htmlFor="review-body" hint={`${draft.length} / 10 000`}>Ваша рецензія {mine ? "" : "(спершу поставте оцінку вище)"}</Label>
          <Textarea id="review-body" value={draft} maxLength={10000} onChange={(e) => setDraft(e.target.value)} placeholder="Що ви почули? Який трек тримає альбом? Кому б ви його порадили?" autoFocus />
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setWriting(false)}>Скасувати</Button>
            <Button variant="primary" onClick={submitReview}>{myReview ? "Зберегти" : "Опублікувати"}</Button>
          </div>
        </section>
      )}

      <div className="mt-14 grid grid-cols-1 gap-12 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0">
          <section aria-labelledby="tracks">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <h2 id="tracks" className="text-xl font-semibold">Пісні</h2>
              {db.signedIn && album.trackCount > 0 && <TracksToggle open={songs} onToggle={() => setSongs(!songs)} />}
            </div>
            <TrackRatings key={album.id} album={album} rating={songs && db.signedIn} onUseAverage={(v) => void rate(v)} />
          </section>

          <div className="mb-4 mt-12 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">Рецензії {details && <span className="num font-normal text-ink-3">{reviews.length}</span>}</h2>
            {reviews.length > 1 && <Segmented label="Сортування рецензій" value={sort} onChange={setSort} options={[{ value: "popular", label: "Популярні" }, { value: "new", label: "Нові" }]} />}
          </div>
          {details === undefined ? <Skeleton className="h-32" /> : details === null ? (
            <p className="text-warning" role="alert">Не вдалося завантажити рецензії. Оновіть сторінку.</p>
          ) : reviews.length ? (
            <div className="space-y-4">{reviews.map((r) => <ReviewCard key={r.id} review={r} />)}</div>
          ) : (
            <EmptyState icon={<PenLine size={22} />} title="Рецензій ще немає" action={<Button size="sm" onClick={() => setWriting(true)}>Написати першу</Button>}>
              Розкажіть, що почули: ваша рецензія буде першою для цього альбому.
            </EmptyState>
          )}
        </div>

        <aside className="space-y-8">
          <section aria-labelledby="crowd" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
            <div className="mb-6 flex items-center justify-between gap-3">
              <div>
                <h2 id="crowd" className="font-semibold">Рейтинг MusicMind</h2>
                <p className="num text-sm text-ink-2">{stats.count > 0 ? <>середня {decimal(stats.avg)} · {count(stats.count, ["оцінка", "оцінки", "оцінок"])}</> : "Ваша оцінка буде першою"}</p>
              </div>
              {stats.count > 0 && <ScoreBadge value={stats.shown} label={`Рейтинг MusicMind ${decimal(stats.shown)}`} />}
            </div>
            <Waveform distribution={stats.distribution} mine={mine} />
          </section>

          <Editions album={album} />
          {db.me.role !== "user" && <AlbumTools album={album} />}

          <section aria-label="Слухати альбом">
            {album.spotifyId && (
              <iframe
                title={`Плеєр Spotify: ${album.title}`}
                src={`https://open.spotify.com/embed/album/${album.spotifyId}`}
                className="h-[352px] w-full rounded-xl border-0"
                allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
                loading="lazy"
              />
            )}
            <a href={spotifyUrl} target="_blank" rel="noreferrer" className="mt-1 inline-flex h-8 items-center gap-2 text-sm text-ink-2 hover:text-ink">
              Слухати в Spotify <ExternalLink size={15} aria-hidden="true" />
            </a>
          </section>
        </aside>
      </div>

      {next.length > 0 && (
        <section aria-labelledby="next" className="mt-14">
          <h2 id="next" className="mb-4 text-xl font-semibold">{db.signedIn ? "Оцініть далі" : "Схожі за жанром"}</h2>
          <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
            {next.map((a) => (
              <div key={a.id} className="min-w-0">
                <AlbumCard album={a} />
                {db.signedIn && <div className="mt-2"><QuickRate album={a} /></div>}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
