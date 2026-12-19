import { Link, useSearchParams } from "react-router-dom";
import { SearchX } from "lucide-react";
import { allTags, useDb } from "@/api/db";
import { AlbumCard } from "@/components/cards";
import { OnlineResults } from "@/components/OnlineResults";
import { Avatar, EmptyState, Input, Segmented } from "@/components/ui";
import { PageHeader } from "@/components/AppShell";
import { compact } from "@/lib/format";

type Tab = "albums" | "artists" | "users";

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const tab = (params.get("tab") as Tab) ?? "albums";
  const db = useDb();
  const res = db.search(q);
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
          <ul className="flex flex-wrap gap-2">
            {allTags(db.albums).map((t) => (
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
              {res.albums.map((a) => <AlbumCard key={a.id} album={a} rating={db.stats(a.id).shown} mine={db.myScore(a.id)} />)}
            </div>
          ) : <Nothing q={q} />)}

          {tab === "artists" && (res.artists.length ? (
            <ul className="divide-y divide-line">
              {res.artists.map((a) => (
                <li key={a.id} className="flex items-center justify-between py-3">
                  <Link to={`/artist/${a.id}`} className="font-medium hover:text-accent">{a.name}</Link>
                  <span className="num text-sm text-ink-3">{compact(a.lastfmListeners)} слухачів</span>
                </li>
              ))}
            </ul>
          ) : <Nothing q={q} />)}

          {tab !== "users" && <OnlineResults q={q} />}

          {tab === "users" && (res.users.length ? (
            <ul className="divide-y divide-line">
              {res.users.map((u) => (
                <li key={u.id} className="flex items-center gap-3 py-3">
                  <Avatar user={u} />
                  <Link to={`/u/${u.username}`} className="font-medium hover:text-accent">{u.displayName}</Link>
                  <span className="text-sm text-ink-3">@{u.username}</span>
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
