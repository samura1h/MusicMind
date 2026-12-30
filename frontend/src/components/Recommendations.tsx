import { useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, BookmarkCheck, Compass, X } from "lucide-react";
import { allTags, useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { Backdrop } from "@/components/Backdrop";
import { Cover } from "@/components/Cover";
import { Button, EmptyState, ScoreBadge, Select, useToast } from "@/components/ui";
import { artistOf } from "@/api/db";
import { genreOptions, hasTag } from "@/lib/genreFamily";
import { count, percent, year } from "@/lib/format";

const PAGE = 12;

/** Власні рекомендації MusicMind, формула (2.7). */
export function Recommendations() {
  const db = useDb();
  const { toggleWant, dismiss, restoreDismissed } = useApp();
  const want = useApp((s) => s.wantToListen);
  const hidden = useApp((s) => s.notInterested.length);
  const toast = useToast();
  const [genre, setGenre] = useState("");
  const [decade, setDecade] = useState("");
  const [newOnly, setNewOnly] = useState(false);
  const filtered = Boolean(genre || decade || newOnly);
  const recs = db.recommendations(db.me.id, (a) => (!genre || hasTag(a, genre))
    && (!decade || Math.floor(a.year / 10) * 10 === Number(decade)), newOnly);
  const all = filtered ? db.recommendations(db.me.id) : recs;
  const decades = [...new Set(db.albums.filter((a) => a.year).map((a) => Math.floor(a.year / 10) * 10))].sort();
  const reset = () => { setGenre(""); setDecade(""); setNewOnly(false); };
  const [shown, setShown] = useState(PAGE);

  return (
    <section aria-labelledby="recs" className="mt-12">
      <h2 id="recs" className="text-xl font-semibold">Радить MusicMind</h2>
      <p className="mb-5 mt-1 max-w-[62ch] text-sm text-ink-2">Найпопулярніше у ваших жанрах з того, чого ви ще не слухали й не оцінювали. Також враховуємо артистів, схожих на ваших улюблених, та оцінки людей із близьким смаком.</p>
      {all.length > 0 && (
        <div className="mb-5 flex flex-wrap items-center gap-2">
          <Select id="rec-genre" label="Жанр порад" value={genre} onChange={setGenre} options={[{ value: "", label: "Усі жанри" }, ...genreOptions(allTags(db.albums))]} />
          <Select id="rec-decade" label="Десятиліття порад" value={decade} onChange={setDecade} options={[{ value: "", label: "Усі роки" }, ...decades.map((d) => ({ value: String(d), label: `${d}-ті` }))]} />
          <label className="inline-flex h-9 cursor-pointer items-center gap-2 px-1 text-sm text-ink-2 hover:text-ink">
            <input type="checkbox" checked={newOnly} onChange={(e) => setNewOnly(e.target.checked)} className="h-4 w-4 accent-accent" /> Лише нові для мене артисти
          </label>
        </div>
      )}
      {filtered && recs.length === 0 ? (
        <EmptyState icon={<Compass size={22} />} title="За цими фільтрами порад немає" action={<Button size="sm" onClick={reset}>Скинути фільтри</Button>}>
          Виберіть інший жанр чи десятиліття або додайте нові альбоми через пошук.
        </EmptyState>
      ) : recs.length === 0 ? (
        <EmptyState icon={<Compass size={22} />} title="Поки нема що порадити" action={<div className="flex flex-wrap justify-center gap-2">
            <Link to="/me/artists"><Button size="sm" variant="primary">Вибрати жанри й виконавців</Button></Link>
            {hidden > 0 && <Button size="sm" onClick={restoreDismissed}>Повернути приховані</Button>}
          </div>}>
          Оцініть кілька альбомів або виберіть улюблених виконавців, і за кілька хвилин поради з'являться.
        </EmptyState>
      ) : (
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {recs.slice(0, shown).map((r) => {
            const saved = want.includes(r.album.id);
            return (
              <li key={r.album.id} className="relative isolate flex gap-4 rounded-[var(--radius-lg)] border border-line bg-surface p-4">
                <Backdrop album={r.album} />
                <Link to={`/album/${r.album.id}`} className="block w-28 shrink-0 self-start sm:w-32"><Cover album={r.album} /></Link>
                <div className="flex min-w-0 flex-1 flex-col">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link to={`/album/${r.album.id}`} className="block truncate text-[17px] font-semibold hover:text-accent">{r.album.title}</Link>
                      <Link to={`/artist/${r.album.artistId}`} className="block truncate text-ink-2 hover:text-ink">{artistOf(r.album).name}</Link>
                      <p className="truncate text-sm text-ink-3"><span className="num">{year(r.album.year)}</span>{r.album.tags[0] && ` · ${r.album.tags[0].tag}`}</p>
                    </div>
                    {db.stats(r.album.id).count > 0 && <ScoreBadge value={db.stats(r.album.id).avg} size="sm" />}
                  </div>
                  <p className="mt-2 text-sm text-ink-2">{r.why[0].toUpperCase() + r.why.slice(1)}</p>
                  <p className="num mt-1 text-xs text-ink-3">Збіг з вашими жанрами {percent(r.genre)}{r.album.listeners > 0 && ` · ${count(r.album.listeners, ["слухач", "слухачі", "слухачів"])}`}</p>
                  <div className="mt-auto flex flex-wrap gap-1 pt-3">
                    <Button size="sm" aria-pressed={saved} onClick={() => { toggleWant(r.album.id); toast(saved ? "Прибрано зі списку" : "Додано до «Хочу послухати»"); }}>
                      {saved ? <BookmarkCheck size={15} /> : <Bookmark size={15} />} Хочу послухати
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => { dismiss(r.album.id); toast("Більше не показуватимемо цей альбом"); }}>
                      <X size={15} /> Не цікаво
                    </Button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {recs.length > shown && <div className="mt-6 flex justify-center"><Button onClick={() => setShown(shown + PAGE)}>Показати ще</Button></div>}
    </section>
  );
}
