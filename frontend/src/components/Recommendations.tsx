import { useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, BookmarkCheck, Compass, X } from "lucide-react";
import { useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { Backdrop } from "@/components/Backdrop";
import { Cover } from "@/components/Cover";
import { Button, EmptyState, ScoreBadge, useToast } from "@/components/ui";
import { Playable } from "@/components/Player";
import { artistOf } from "@/api/db";
import { percent, year } from "@/lib/format";

const PAGE = 12;

/** Власні рекомендації MusicMind, формула (2.7). */
export function Recommendations() {
  const db = useDb();
  const { toggleWant, dismiss, restoreDismissed } = useApp();
  const want = useApp((s) => s.wantToListen);
  const toast = useToast();
  const recs = db.recommendations(db.me.id);
  const [shown, setShown] = useState(PAGE);

  return (
    <section aria-labelledby="recs" className="mt-12">
      <h2 id="recs" className="text-xl font-semibold">Радить MusicMind</h2>
      <p className="mb-5 mt-1 max-w-[62ch] text-sm text-ink-2">Альбоми, яких ви ще не слухали й не оцінювали: за вашими жанрами та артистами, схожими на тих, кого ви слухаєте.</p>
      {recs.length === 0 ? (
        <EmptyState icon={<Compass size={22} />} title="Поки нема що порадити" action={<Button size="sm" onClick={restoreDismissed}>Повернути приховані</Button>}>
          Оцініть кілька альбомів або підключіть Spotify: поради з'являться за кілька хвилин після імпорту. Додайте нові альбоми через пошук.
        </EmptyState>
      ) : (
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {recs.slice(0, shown).map((r) => {
            const saved = want.includes(r.album.id);
            return (
              <li key={r.album.id} className="relative isolate flex gap-4 rounded-[var(--radius-lg)] border border-line bg-surface p-4">
                <Backdrop album={r.album} />
                <Playable album={r.album} className="w-28 shrink-0 self-start sm:w-32"><Link to={`/album/${r.album.id}`} className="block"><Cover album={r.album} /></Link></Playable>
                <div className="flex min-w-0 flex-1 flex-col">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link to={`/album/${r.album.id}`} className="block truncate text-[17px] font-semibold hover:text-accent">{r.album.title}</Link>
                      <Link to={`/artist/${r.album.artistId}`} className="block truncate text-ink-2 hover:text-ink">{artistOf(r.album).name} · <span className="num">{year(r.album.year)}</span>{r.album.tags[0] && ` · ${r.album.tags[0].tag}`}</Link>
                    </div>
                    <ScoreBadge value={db.stats(r.album.id).shown} size="sm" />
                  </div>
                  <p className="mt-2 text-sm text-ink-2">{r.why[0].toUpperCase() + r.why.slice(1)}</p>
                  <p className="num mt-1 text-xs text-ink-3">Збіг з профілем {percent(r.genre)}</p>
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
