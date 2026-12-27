import { Link, useSearchParams } from "react-router-dom";
import { SearchX } from "lucide-react";
import { useDb } from "@/api/db";
import type { Artist } from "@/api/types";
import { GenreAlbums, GenreTiles } from "@/components/Genres";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { AlbumCard } from "@/components/cards";
import { HeartButton } from "@/components/HeartButton";
import { OnlineResults } from "@/components/OnlineResults";
import { Avatar, EmptyState, Input, Segmented } from "@/components/ui";
import { PageHeader } from "@/components/AppShell";
import { compact, count } from "@/lib/format";

type Tab = "albums" | "artists" | "users";

export function ArtistGrid({ artists }: { artists: Artist[] }) {
  return (
    <ul className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
      {artists.map((a) => (
        <li key={a.id} className="relative min-w-0">
          <Link to={`/artist/${a.id}`} className="group block">
            <ArtistPhoto artist={a} className="text-4xl" />
            <span className="mt-3 block truncate text-center font-medium group-hover:text-accent">{a.name}</span>
            {a.lastfmListeners > 0 && <span className="num block text-center text-sm text-ink-3">{compact(a.lastfmListeners)} слухачів</span>}
          </Link>
          {/* квадратна рамка розміром з фото, щоб сердечко стояло на його краю */}
          <div className="pointer-events-none absolute inset-x-0 top-0 aspect-square"><HeartButton artist={a} className="pointer-events-auto absolute bottom-[4%] right-[4%]" /></div>
        </li>
      ))}
    </ul>
  );
}

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const genre = params.get("genre") ?? "";
  const db = useDb();
  const res = db.search(q);
  // Вкладки лише з результатами: порожніх «Артисти 0» чи «Люди 0» не показуємо
  const tabs = ([
    { value: "albums", label: "Альбоми", n: res.albums.length },
    { value: "artists", label: "Артисти", n: res.artists.length },
    { value: "users", label: "Люди", n: res.users.length },
  ] satisfies { value: Tab; label: string; n: number }[]).filter((t) => t.n > 0);
  const asked = params.get("tab");
  const tab = tabs.find((t) => t.value === asked)?.value ?? tabs[0]?.value;
  const set = (patch: Record<string, string>) => setParams({ q, ...(asked ? { tab: asked } : {}), ...patch }, { replace: true });

  return (
    <div>
      <PageHeader title="Пошук">Будь-яка пісня, гурт чи альбом: спочатку ваш каталог, нижче — увесь Apple Music.</PageHeader>

      <div className="md:hidden mb-6">
        <label htmlFor="m-search" className="sr-only">Пошук</label>
        <Input id="m-search" value={q} onChange={(e) => set({ q: e.target.value })} placeholder="Пісня, гурт або альбом" autoFocus />
      </div>

      {!q ? (genre ? <GenreAlbums key={genre} family={genre} /> : <GenreTiles />) : (
        <>
          <div className="mb-6 flex flex-wrap items-center gap-4">
            {tabs.length > 1 && (
              <Segmented<Tab> label="Тип результатів" value={tab} onChange={(v) => set({ tab: v })} options={tabs.map((t) => ({ value: t.value, label: `${t.label} ${t.n}` }))} />
            )}
            <p className="text-sm text-ink-3">{tabs.length === 1 && `${tabs[0].label} `}за запитом «{q}»</p>
          </div>

          {!tab && <Nothing q={q} />}
          {tab === "albums" && (
            <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
              {res.albums.map((a) => <AlbumCard key={a.id} album={a} rating={db.stats(a.id).shown} mine={db.myValue(a.id)} />)}
            </div>
          )}
          {tab === "artists" && <ArtistGrid artists={res.artists} />}
          {tab === "users" && (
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
          )}

          {/* шукаємо й у вкладці людей: шукане може бути гуртом, якого в каталозі ще немає */}
          <OnlineResults q={q} />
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
