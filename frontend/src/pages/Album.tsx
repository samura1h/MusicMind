import { useState, useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { Bookmark, BookmarkCheck, ExternalLink, ListMusic, PenLine } from "lucide-react";
import { albumsById, artistOf, useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { Cover } from "@/components/Cover";
import { AddToList } from "@/components/AddToList";
import { RatingInput } from "@/components/RatingInput";
import { Waveform } from "@/components/Waveform";
import { AlbumCard, ReviewCard } from "@/components/cards";
import { resolveSpotify } from "@/components/Player";
import { Button, EmptyState, Label, ScoreBadge, Segmented, Textarea, useToast } from "@/components/ui";
import { cosine, tagsToVector } from "@/lib/model";
import { count, decimal } from "@/lib/format";
import NotFound from "./NotFound";

export default function AlbumPage() {
  const { id = "" } = useParams();
  const album = albumsById.get(id);
  if (!album) return <NotFound />;
  return <AlbumView key={id} albumId={id} />;
}

function AlbumView({ albumId }: { albumId: string }) {
  const db = useDb();
  const album = albumsById.get(albumId)!;
  const artist = artistOf(album);
  const stats = db.stats(album.id);
  const mine = db.myScore(album.id);
  const { setScore, saveReview, toggleWant } = useApp();
  const want = useApp((s) => s.wantToListen.includes(album.id));
  const toast = useToast();
  const canResolve = !album.spotifyId && Boolean(db.integrations.spotify.connected);

  // Плеєр на сторінці: альбоми з Apple Music отримують посилання на Spotify при першому відкритті
  useEffect(() => { if (canResolve) void resolveSpotify(albumId); }, [albumId, canResolve]);

  const [sort, setSort] = useState<"popular" | "new">("popular");
  const [writing, setWriting] = useState(false);
  const myReview = db.reviewsOf(album.id).find((r) => r.userId === db.me.id);
  const [draft, setDraft] = useState(myReview?.body ?? "");

  const reviews = db.reviewsOf(album.id)
    .slice()
    .sort((a, b) => (sort === "popular" ? b.likes - a.likes : b.date.localeCompare(a.date)));

  const similar = db.albums
    .filter((a) => a.id !== album.id)
    .map((a) => ({ a, s: cosine(tagsToVector(album.tags), tagsToVector(a.tags)) }))
    .sort((x, y) => y.s - x.s)
    .slice(0, 4);

  const spotifyUrl = album.spotifyId
    ? `https://open.spotify.com/album/${album.spotifyId}`
    : `https://open.spotify.com/search/${encodeURIComponent(`${artist.name} ${album.title}`)}`;

  const submitReview = async () => {
    if (!mine) return toast("Спершу поставте оцінку — рецензія прив'язана до неї");
    if (draft.trim().length < 20) return toast("Рецензія має бути хоча б 20 символів");
    if (!(await saveReview(album.id, draft.trim(), myReview?.id))) return;
    setWriting(false);
    toast(myReview ? "Рецензію оновлено" : "Рецензію опубліковано");
  };

  return (
    <div>
      {/* Підсвітка сторінки кольором обкладинки — частина фірмового прийому */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[520px] opacity-45"
        style={{ background: `radial-gradient(60% 70% at 30% 0%, ${album.palette[0]}55, transparent 70%)` }}
      />

      <div className="grid grid-cols-1 gap-8 md:grid-cols-[300px_1fr] md:gap-10">
        <Cover album={album} size="xl" priority className="max-w-[260px] md:max-w-[340px]" />

        <div className="flex min-w-0 flex-col">
          <p className="text-sm text-ink-2">
            Альбом · <span className="num">{album.year}</span>
            {album.tracks.length > 0 && <> · {count(album.tracks.length, ["трек", "треки", "треків"])}</>}
          </p>
          <h1 className="mt-1 text-3xl font-semibold md:text-5xl md:leading-[1.05]">{album.title}</h1>
          <Link to={`/artist/${artist.id}`} className="mt-2 w-fit text-lg text-ink-2 hover:text-accent">{artist.name}</Link>

          <ul className="mt-4 flex flex-wrap gap-2" aria-label="Жанри">
            {album.tags.map((t) => (
              <li key={t.tag}>
                <Link to={`/charts?genre=${encodeURIComponent(t.tag)}`} className="inline-flex h-7 items-center rounded-full border border-line px-3 text-sm text-ink-2 hover:border-line-strong hover:text-ink">
                  {t.tag}
                </Link>
              </li>
            ))}
          </ul>

          <div className="mt-8 grid gap-8 rounded-[var(--radius-lg)] border border-line bg-surface/80 p-5 lg:grid-cols-[auto_1fr] lg:items-center">
            <div className="flex items-center gap-4">
              <ScoreBadge value={stats.shown} size="lg" label={`Рейтинг MusicMind ${decimal(stats.shown)}`} />
              <div className="text-sm">
                <p className="font-medium">Рейтинг MusicMind</p>
                <p className="num text-ink-2">середня {decimal(stats.avg)} · {count(stats.count, ["оцінка", "оцінки", "оцінок"])}</p>
              </div>
            </div>
            <Waveform distribution={stats.distribution} mine={mine} />
          </div>

          <div className="mt-6 max-w-xl">
            <RatingInput
              value={mine}
              onChange={async (v) => {
                if (!(await setScore(album.id, v))) return;
                toast(v ? `Оцінку ${String(v).replace(".", ",")} збережено` : "Оцінку прибрано");
              }}
            />
          </div>

          <div className="mt-6 flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => setWriting((w) => !w)} aria-expanded={writing}>
              <PenLine size={17} aria-hidden="true" /> {myReview ? "Редагувати рецензію" : "Написати рецензію"}
            </Button>
            <Button onClick={() => { toggleWant(album.id); toast(want ? "Прибрано зі «Хочу послухати»" : "Додано до «Хочу послухати»"); }} aria-pressed={want}>
              {want ? <BookmarkCheck size={17} className="text-accent" /> : <Bookmark size={17} />} Хочу послухати
            </Button>
            <AddToList albumId={album.id} />
            <a href={spotifyUrl} target="_blank" rel="noreferrer">
              <Button variant="ghost">Слухати в Spotify <ExternalLink size={15} aria-hidden="true" /></Button>
            </a>
          </div>
        </div>
      </div>

      {album.spotifyId && (
        <section aria-label="Слухати альбом" className="mt-8 max-w-3xl">
          <iframe
            title={`Плеєр Spotify: ${album.title}`}
            src={`https://open.spotify.com/embed/album/${album.spotifyId}`}
            className="h-[352px] w-full rounded-xl border-0"
            allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
            loading="lazy"
          />
        </section>
      )}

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

      <div className="mt-14 grid grid-cols-1 gap-12 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">Рецензії <span className="num font-normal text-ink-3">{reviews.length}</span></h2>
            <Segmented label="Сортування рецензій" value={sort} onChange={setSort} options={[{ value: "popular", label: "Популярні" }, { value: "new", label: "Нові" }]} />
          </div>
          {reviews.length ? (
            <div className="space-y-4">{reviews.map((r) => <ReviewCard key={r.id} review={r} />)}</div>
          ) : (
            <EmptyState icon={<PenLine size={22} />} title="Рецензій ще немає" action={<Button size="sm" onClick={() => setWriting(true)}>Написати першу</Button>}>
              Розкажіть, що почули: ваша рецензія буде першою для цього альбому.
            </EmptyState>
          )}
        </div>

        <aside className="space-y-10">
          <section aria-labelledby="tracks">
            <h2 id="tracks" className="mb-3 text-xl font-semibold">Трекліст</h2>
            {album.tracks.length ? (
              <ol className="divide-y divide-line">
                {album.tracks.map((t) => (
                  <li key={t.position} className="flex gap-3 py-2 text-sm">
                    <span className="num w-5 text-right text-ink-3">{t.position}</span>
                    <span className="text-ink-2">{t.title}</span>
                  </li>
                ))}
              </ol>
            ) : (
              <EmptyState icon={<ListMusic size={20} />} title="Трекліст ще не завантажено">Для цього альбому MusicBrainz ще не дав списку треків.</EmptyState>
            )}
          </section>
          <section aria-labelledby="similar">
            <h2 id="similar" className="mb-4 text-xl font-semibold">Схожі за жанром</h2>
            <div className="grid grid-cols-2 gap-x-4 gap-y-6">
              {similar.map(({ a }) => <AlbumCard key={a.id} album={a} rating={db.stats(a.id).shown} />)}
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
