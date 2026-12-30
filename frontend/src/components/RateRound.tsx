import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Clock, Headphones } from "lucide-react";
import { albumsById, artistOf, useDb } from "@/api/db";
import { ROUND_SIZE, useApp } from "@/store/app";
import { AlbumRating } from "./AlbumRating";
import { Backdrop } from "./Backdrop";
import { Cover } from "./Cover";
import { Sleeve } from "./Sleeve";
import { TrackRatings, TracksToggle } from "./TrackRatings";
import { Button, EmptyState, ScoreBadge } from "./ui";
import { cn } from "@/lib/cn";
import { count, score as fmt, year } from "@/lib/format";
import { nextRound } from "@/lib/rounds";

const PER_ARTIST = 2; // стільки альбомів одного артиста за підхід

/** Підбір з 10 альбомів, новий кожні 4 години: альбом загалом, його пісні, «Далі», а в кінці підсумок. */
export function RateRound() {
  const db = useDb();
  const { skipped, skip, restoreSkipped, round: saved, addToRound, syncRound, reload, setScore } = useApp();
  const round = saved.filter((id) => albumsById.has(id)); // пройдені альбоми по порядку: оцінені й пропущені
  const [current, setCurrent] = useState<string | null>(null); // null — наступний з черги
  const [songs, setSongs] = useState(false);
  const [preview, setPreview] = useState<number | null>(null);

  useEffect(() => {
    syncRound();
    const timer = setInterval(() => { if (syncRound()) void reload(); }, 15_000);
    return () => clearInterval(timer);
  }, [syncRound, reload, db.me.id]);

  const offered = useMemo(() => (db.signedIn ? db.recommendations(db.me.id).map((r) => r.album) : []), [db]);
  // Поради перераховуються після кожної оцінки, тож пройдені альбоми артиста рахуємо тут
  const met = (artistId: string) => round.filter((id) => albumsById.get(id)!.artistId === artistId).length;
  const queue = offered.filter((a) => db.myScore(a.id) === undefined && !skipped.includes(a.id) && !round.includes(a.id) && met(a.artistId) < PER_ARTIST)
    .slice(0, 30).map((a) => a.id);
  // Оцінений альбом лишається на екрані, доки не натиснуть «Далі»: можна оцінити ще й пісні
  const shown = current && albumsById.has(current) ? current : round.length < ROUND_SIZE ? queue[0] : undefined;
  const index = shown ? round.indexOf(shown) : -1; // -1 — ще не пройдений
  const mine = shown ? db.myScore(shown) : undefined;

  // Відкриті пісні тримають альбом на екрані: коли оцінено 80% пісень, альбом отримує бал сам
  useEffect(() => { if (songs && shown && !current) setCurrent(shown); }, [songs, shown, current]);
  useEffect(() => { if (shown && index < 0 && mine !== undefined) addToRound(shown); }, [shown, index, mine, addToRound]);

  const go = (id: string | null) => { setPreview(null); setCurrent(id); };
  const forward = () => go(index < 0 ? null : round[index + 1] ?? null);
  const previous = index < 0 ? round.at(-1) : round[index - 1];
  const backButton = previous && <Button variant="ghost" onClick={() => go(previous)}><ArrowLeft size={17} aria-hidden="true" /> Назад</Button>;

  if (!shown) {
    if (round.length > 0) return <Finish round={round} more={queue.length} onOpen={go} back={backButton} />;
    if (skipped.length > 0) {
      return <EmptyState icon={<Headphones size={22} />} title="Ви пропустили всі альбоми" action={<Button size="sm" onClick={restoreSkipped}>Показати пропущені</Button>} />;
    }
    if (!db.signedIn) {
      return <EmptyState icon={<Headphones size={22} />} title="Увійдіть, щоб оцінювати альбоми" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />;
    }
    return db.tasteKnown || db.ratingsOf(db.me.id).length > 0 ? (
      <EmptyState icon={<Headphones size={22} />} title="Нових альбомів для оцінки поки немає" action={<Link to="/me/artists"><Button size="sm">Додати жанри й виконавців</Button></Link>}>
        Добираємо їх за вашими жанрами, зазвичай це займає кілька хвилин.
      </EmptyState>
    ) : <ChooseGenres />;
  }

  const album = albumsById.get(shown)!;
  const place = index < 0 ? round.length + 1 : index + 1;
  const rated = round.filter((id) => db.myScore(id) !== undefined).length;
  const rate = async (value: number | null) => {
    setCurrent(shown);
    if ((await setScore(shown, value)) && value) addToRound(shown);
  };

  return (
    <section aria-labelledby="next-title" className="relative isolate rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:p-6">
      <Backdrop key={album.id} album={album} />
      <div className="mb-6">
        <div className="num flex flex-wrap justify-between gap-x-4 text-sm text-ink-2">
          <p>Альбом {place} з {ROUND_SIZE}</p>
          {round.length > 0 && <p>{rated} оцінено{round.length > rated && ` · ${round.length - rated} без оцінки`}</p>}
        </div>
        <div className="mt-2 flex gap-1" aria-hidden="true">
          {Array.from({ length: ROUND_SIZE }, (_, i) => (
            // Помаранчевий — оцінено, світло-сірий — пропущено, темний — ще попереду
            <span key={i} className={cn(
              "h-1.5 flex-1 rounded-full transition-colors duration-150",
              i >= round.length ? "bg-ink/12" : db.myScore(round[i]) !== undefined ? "bg-accent" : "bg-ink/50",
              i === place - 1 && "outline-2 outline-offset-2 outline-ink/40",
            )} />
          ))}
        </div>
      </div>
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-[240px_1fr]">
        <Link to={`/album/${album.id}`} aria-label={`Відкрити ${album.title}`} className="block max-w-[260px] self-start sm:max-w-none"><Sleeve key={album.id} album={album} value={preview ?? db.myValue(shown)} /></Link>
        <div className="min-w-0 self-center">
          <h2 id="next-title" className="text-3xl font-semibold leading-tight"><Link to={`/album/${album.id}`} className="hover:text-accent">{album.title}</Link></h2>
          <p className="text-ink-2">
            <Link to={`/artist/${album.artistId}`} className="hover:text-ink">{artistOf(album).name}</Link> · <span className="num">{year(album.year)}</span>{album.tags[0] && ` · ${album.tags[0].tag}`}
          </p>
          <p className="num mt-1 text-sm text-ink-2">Оцініть, якщо слухали, або пропустіть</p>
        </div>
      </div>
      <div className="mt-6"><AlbumRating album={album} onRate={rate} onPreview={setPreview} /></div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="primary" disabled={!mine && index < 0} onClick={forward}>{place === ROUND_SIZE && index >= 0 ? "Завершити" : "Далі"}</Button>
        {!mine && index < 0 && <Button onClick={() => { skip(shown); go(null); }}>Пропустити</Button>}
        {backButton}
      </div>
      <div className="mt-6 border-t border-ink/10 pt-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-semibold">Пісні альбому <span className="text-sm font-normal text-ink-2">необов'язково</span></h3>
          <TracksToggle open={songs} onToggle={() => setSongs(!songs)} />
        </div>
        {songs && <div className="mt-3"><TrackRatings key={shown} album={album} rating onUseAverage={rate} /></div>}
      </div>
    </section>
  );
}

/** Замість порад, доки людина не вибрала жанри. */
export function ChooseGenres() {
  return (
    <EmptyState icon={<Headphones size={22} />} title="Розкажіть, що ви любите" action={<Link to="/me/artists"><Button variant="primary">Вибрати жанри й виконавців</Button></Link>}>
      Тоді тут з'являться альбоми для оцінки, дібрані саме для вас.
    </EmptyState>
  );
}

function Finish({ round, more, onOpen, back }: {
  round: string[]; more: number; onOpen: (albumId: string) => void; back: ReactNode;
}) {
  const db = useDb();
  const passed = round.map((id) => ({ album: albumsById.get(id)!, score: db.myValue(id) }));
  const scores = passed.flatMap((p) => (p.score === undefined ? [] : [p.score]));
  const missed = passed.length - scores.length;
  return (
    <section aria-labelledby="finish-title" className="rounded-[var(--radius-lg)] border border-line bg-surface p-6 text-center md:p-8">
      <CheckCircle2 size={36} className="mx-auto text-success" aria-hidden="true" />
      <h2 id="finish-title" className="mt-3 text-2xl font-semibold">Це все!</h2>
      <p className="mt-1 text-ink-2">
        {scores.length > 0
          ? <>Ви оцінили {count(scores.length, ["альбом", "альбоми", "альбомів"])}, середній бал <span className="num text-ink">{fmt(scores.reduce((a, b) => a + b, 0) / scores.length)}</span>. </>
          : "Цього разу ви нічого не оцінили. "}
        {missed > 0 ? `Без оцінки: ${missed}. Натисніть на сіру обкладинку, щоб оцінити.` : more === 0 && "Нові з'являться, коли ми доберемо ще музику за вашим смаком."}
      </p>
      <ul className="mx-auto mt-6 grid max-w-xl grid-cols-5 gap-3">
        {passed.map(({ album, score }) => (
          <li key={album.id} className="relative">
            {score === undefined ? (
              <button type="button" onClick={() => onOpen(album.id)} aria-label={`Оцінити ${album.title}`} title={album.title} className="pressable group block w-full">
                <Cover album={album} className="opacity-40 grayscale transition-opacity duration-150 group-hover:opacity-80" />
                <span className="absolute inset-x-0 bottom-1 text-center text-xs font-medium" aria-hidden="true">без оцінки</span>
              </button>
            ) : (
              <>
                <Link to={`/album/${album.id}`} aria-label={`${album.title}, ваш бал ${fmt(score)}`} title={album.title}><Cover album={album} /></Link>
                <span className="pointer-events-none absolute bottom-1 right-1"><ScoreBadge value={score} size="sm" /></span>
              </>
            )}
          </li>
        ))}
      </ul>
      <p className="num mt-6 flex items-center justify-center gap-2 text-ink-2">
        <Clock size={17} aria-hidden="true" /> <span>Підбір оновиться <span className="font-medium text-ink">{nextRound()}</span></span>
      </p>
      {back && <div className="mt-3 flex justify-center">{back}</div>}
    </section>
  );
}
