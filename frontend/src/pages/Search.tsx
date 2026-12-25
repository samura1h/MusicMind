import { Link, useSearchParams } from "react-router-dom";
import { SearchX } from "lucide-react";
import { allTags, useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { Backdrop } from "@/components/Backdrop";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { Cover } from "@/components/Cover";
import { AlbumCard } from "@/components/cards";
import { OnlineResults } from "@/components/OnlineResults";
import { Avatar, EmptyState, Input, Segmented } from "@/components/ui";
import { PageHeader } from "@/components/AppShell";
import { compact, count } from "@/lib/format";

type Tab = "albums" | "artists" | "users";

/** Найбільші жанри каталогу; у кожного своя обкладинка, без повторів. */
function topGenres(albums: Album[], plays: (id: string) => number) {
  const used = new Set<string>();
  return allTags(albums)
    .map((tag) => ({ tag, found: albums.filter((a) => a.tags.some((t) => t.tag === tag && t.weight >= 50)) }))
    .sort((a, b) => b.found.length - a.found.length)
    .slice(0, 12)
    .map(({ tag, found }) => {
      const cover = found.filter((a) => a.coverUrl && !used.has(a.id)).sort((a, b) => plays(b.id) - plays(a.id))[0] ?? found[0];
      used.add(cover.id);
      return { tag, total: found.length, cover };
    });
}

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const tab = (params.get("tab") as Tab) ?? "albums";
  const db = useDb();
  const res = db.search(q);
  const genres = q ? [] : topGenres(db.albums, (id) => db.stats(id).count);
  const set = (patch: Record<string, string>) => setParams({ q, tab, ...patch }, { replace: true });

  return (
    <div>
      <PageHeader title="Пошук">Будь-яка пісня, гурт чи альбом: спочатку ваш каталог, нижче — увесь Apple Music.</PageHeader>

      <div className="md:hidden mb-6">
        <label htmlFor="m-search" className="sr-only">Пошук</label>
        <Input id="m-search" value={q} onChange={(e) => set({ q: e.target.value })} placeholder="Пісня, гурт або альбом" autoFocus />
      </div>

      {!q ? (
        <section aria-labelledby="genres">
          <h2 id="genres" className="mb-4 text-xl font-semibold">Почніть із жанру</h2>
          <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {genres.map(({ tag, total, cover }) => (
              <li key={tag}>
                <button onClick={() => set({ q: tag })} className="pressable group relative isolate flex h-36 w-full flex-col items-start overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface p-4 text-left hover:border-line-strong">
                  <Backdrop album={cover} />
                  <span className="block text-lg font-semibold leading-tight">{tag}</span>
                  <span className="num mt-1 block text-sm text-ink-2">{count(total, ["альбом", "альбоми", "альбомів"])}</span>
                  <span className="absolute -bottom-4 -right-3 block w-20 rotate-12 transition-transform duration-150 ease-out group-hover:-translate-y-1.5 md:w-24"><Cover album={cover} /></span>
                </button>
              </li>
            ))}
          </ul>
          <h3 className="mb-3 mt-10 font-semibold">Інші жанри</h3>
          <ul className="flex flex-wrap gap-2">
            {allTags(db.albums).filter((t) => !genres.some((g) => g.tag === t)).map((t) => (
              <li key={t}>
                <button onClick={() => set({ q: t })} className="pressable h-9 rounded-full border border-line bg-surface px-4 text-sm text-ink-2 hover:border-line-strong hover:text-ink">{t}</button>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <>
          <div className="mb-6 flex flex-wrap items-center gap-4">
            <Segmented<Tab> label="Тип результатів" value={tab} onChange={(v) => set({ tab: v })} options={[
              { value: "albums", label: `Альбоми ${res.albums.length}` },
              { value: "artists", label: `Артисти ${res.artists.length}` },
              { value: "users", label: `Люди ${res.users.length}` },
            ]} />
            <p className="text-sm text-ink-3">за запитом «{q}»</p>
          </div>

          {tab === "albums" && (res.albums.length ? (
            <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
              {res.albums.map((a) => <AlbumCard key={a.id} album={a} rating={db.stats(a.id).shown} mine={db.myValue(a.id)} />)}
            </div>
          ) : <Nothing q={q} />)}

          {tab === "artists" && (res.artists.length ? (
            <ul className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
              {res.artists.map((a) => (
                  <li key={a.id} className="min-w-0">
                    <Link to={`/artist/${a.id}`} className="group block">
                      <ArtistPhoto artist={a} className="text-4xl" />
                      <span className="mt-3 block truncate text-center font-medium group-hover:text-accent">{a.name}</span>
                      {a.lastfmListeners > 0 && <span className="num block text-center text-sm text-ink-3">{compact(a.lastfmListeners)} слухачів</span>}
                    </Link>
                  </li>
              ))}
            </ul>
          ) : <Nothing q={q} />)}

          {tab !== "users" && <OnlineResults q={q} />}

          {tab === "users" && (res.users.length ? (
            <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {res.users.map((u) => (
                <li key={u.id}>
                  <Link to={`/u/${u.username}`} className="pressable group flex items-center gap-4 rounded-[var(--radius-lg)] border border-line bg-surface p-4 hover:border-line-strong">
                    <Avatar user={u} size={56} />
                    <span className="min-w-0">
                      <span className="block truncate font-semibold group-hover:text-accent">{u.displayName}</span>
                      <span className="block truncate text-sm text-ink-3">@{u.username} · {count(db.ratingsOf(u.id).length, ["оцінка", "оцінки", "оцінок"])}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <Nothing q={q} />)}
        </>
      )}
    </div>
  );
}

function Nothing({ q }: { q: string }) {
  return (
    <EmptyState icon={<SearchX size={22} />} title={`У каталозі MusicMind за запитом «${q}» поки нічого`}>
      Перевірте написання або шукайте англійською назвою. Нижче з'являться збіги з Apple Music, якщо вони є.
    </EmptyState>
  );
}
