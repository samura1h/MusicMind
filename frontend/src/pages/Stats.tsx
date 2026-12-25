import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Headphones, Music } from "lucide-react";
import { api } from "@/api/client";
import { albumsById, artistOf, artistsById, useDb } from "@/api/db";
import type { Album, Artist } from "@/api/types";
import { cn } from "@/lib/cn";
import { PageHeader } from "@/components/AppShell";
import { BarList, Columns } from "@/components/charts";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { Backdrop } from "@/components/Backdrop";
import { Cover } from "@/components/Cover";
import { Streak } from "@/components/Streak";
import { HistoryUpload } from "@/components/HistoryUpload";
import { Button, EmptyState, Segmented, Skeleton } from "@/components/ui";
import { count, date, duration, num, percent } from "@/lib/format";

type Period = "day" | "week" | "month" | "year" | "all";
interface Top { plays: number; ms: number }
interface Listening {
  period: Period; date: string; since: string | null; totalMs: number; plays: number; estimated: number;
  tracks: number; artists: number; albums: number; activeDays: number; avgMsPerDay: number;
  timeline: { unit: "day" | "month"; points: { date: string; plays: number; ms: number }[] };
  hours: number[]; weekdays: number[];
  topTracks: (Top & { title: string; artist: string; artistId: string; albumId: string | null })[];
  topArtists: (Top & { id: string; name: string })[];
  topAlbums: (Top & { id: string; title: string; artist: string })[];
  genres: { tag: string; ms: number }[];
  gaps?: { from: string; to: string }[]; // коли Spotify міг віддати не все
  recent: { title: string; artist: string; artistId: string; albumId: string | null; playedAt: string }[];
}

const periods = [
  { value: "day", label: "День" }, { value: "week", label: "7 днів" }, { value: "month", label: "30 днів" },
  { value: "year", label: "Рік" }, { value: "all", label: "Весь час" },
] as const;
const weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"];
const plays = (n: number) => count(n, ["прослуховування", "прослуховування", "прослуховувань"]);
// Дати з бекенду — календарні: форматуємо їх в UTC, щоб день не зсунувся
const day = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", timeZone: "UTC" });
const month = new Intl.DateTimeFormat("uk-UA", { month: "short", year: "2-digit", timeZone: "UTC" });
const clock = new Intl.DateTimeFormat("uk-UA", { hour: "2-digit", minute: "2-digit" });

function Panel({ id, title, children, className }: { id: string; title: string; children: React.ReactNode; className?: string }) {
  return (
    <section aria-labelledby={id} className={`min-w-0 rounded-[var(--radius-lg)] border border-line bg-surface p-5 ${className ?? ""}`}>
      <h2 id={id} className="mb-5 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function TopList({ rows }: { rows: (Top & { key: string; title: string; to?: string; sub?: string; albumId?: string | null; performer?: Artist })[] }) {
  return (
    <ol className="divide-y divide-line">
      {rows.map((r, i) => {
        const album = r.albumId ? albumsById.get(r.albumId) : undefined;
        return (
          <li key={r.key} className="flex items-center gap-3 py-2.5 text-sm">
            <span className="num w-5 shrink-0 text-right text-ink-3">{i + 1}</span>
            {album && <div className="w-11 shrink-0"><Cover album={album} /></div>}
            {r.performer && <div className="w-11 shrink-0"><ArtistPhoto artist={r.performer} /></div>}
            <div className="min-w-0 flex-1">
              {r.to ? <Link to={r.to} className="block truncate font-medium hover:text-accent">{r.title}</Link> : <p className="truncate font-medium">{r.title}</p>}
              {r.sub && <p className="truncate text-ink-3">{r.sub}</p>}
            </div>
            <div className="num shrink-0 text-right">
              <p>{num(r.plays)}<span className="sr-only"> прослуховувань</span></p>
              <p className="text-xs text-ink-3">{duration(r.ms)}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** Альбом, який за період слухали найчастіше: велика обкладинка й світло від неї. */
function Favourite({ album, top, oneDay }: { album: Album; top: Top; oneDay: boolean }) {
  return (
    <section aria-labelledby="favourite" className="relative isolate flex items-center gap-5 rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:gap-6">
      <Backdrop album={album} />
      <Link to={`/album/${album.id}`} tabIndex={-1} aria-hidden="true" className="w-28 shrink-0 md:w-44"><Cover album={album} priority /></Link>
      <div className="min-w-0">
        <h2 id="favourite" className="text-sm text-ink-2">{oneDay ? "Найбільше того дня" : "Найбільше за цей період"}</h2>
        <Link to={`/album/${album.id}`} className="mt-1 line-clamp-2 text-2xl font-semibold leading-tight hover:text-accent md:text-3xl">{album.title}</Link>
        <Link to={`/artist/${album.artistId}`} className="mt-1 block truncate text-ink-2 hover:text-ink">{artistOf(album).name}</Link>
        <p className="num mt-4 text-sm">{plays(top.plays)}</p>
      </div>
    </section>
  );
}

function dayName(d: Date) {
  const ago = (n: number) => { const x = new Date(); x.setDate(x.getDate() - n); return x.toDateString(); };
  if (d.toDateString() === ago(0)) return "Сьогодні";
  if (d.toDateString() === ago(1)) return "Вчора";
  return date(d.toISOString());
}

/** Останні треки за днями; той самий трек кілька разів поспіль — один рядок. */
function Recent({ rows }: { rows: Listening["recent"] }) {
  const days: { name: string; items: (Listening["recent"][number] & { times: number })[] }[] = [];
  for (const row of rows) {
    const name = dayName(new Date(row.playedAt));
    if (days.at(-1)?.name !== name) days.push({ name, items: [] });
    const { items } = days.at(-1)!;
    const last = items.at(-1);
    if (last && last.title === row.title && last.artistId === row.artistId) last.times += 1;
    else items.push({ ...row, times: 1 });
  }
  return (
    <div className="space-y-6">
      {days.map((d) => (
        <section key={d.name} aria-label={d.name}>
          <h3 className="mb-2 text-sm font-medium text-ink-2">{d.name}</h3>
          <ul className="grid grid-cols-1 gap-x-10 gap-y-1 lg:grid-cols-2">
            {d.items.map((r) => {
              const album = r.albumId ? albumsById.get(r.albumId) : undefined;
              return (
                <li key={r.playedAt + r.title} className="flex min-w-0 items-center gap-3 py-1.5 text-sm">
                  <div className="w-11 shrink-0">
                    {album ? <Cover album={album} /> : (
                      <div className="grid aspect-square place-items-center rounded-[var(--radius-xs)] bg-raised text-ink-3"><Music size={18} aria-hidden="true" /></div>
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="flex min-w-0 items-baseline gap-2">
                      {album ? <Link to={`/album/${album.id}`} className="truncate font-medium hover:text-accent">{r.title}</Link> : <span className="truncate font-medium">{r.title}</span>}
                      {r.times > 1 && <span className="num shrink-0 text-xs text-ink-3">{count(r.times, ["раз", "рази", "разів"])}</span>}
                    </p>
                    <Link to={`/artist/${r.artistId}`} className="block truncate text-ink-3 hover:text-ink">{r.artist}</Link>
                  </div>
                  <time dateTime={r.playedAt} className="num shrink-0 text-ink-3">{clock.format(new Date(r.playedAt))}</time>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}

const albumLink = (id: string | null) => (id && albumsById.has(id) ? `/album/${id}` : undefined);

/** Чи бракує в історії початку вибраного періоду. */
function startsLate(s: Listening) {
  const days = { day: 0, week: 7, month: 30, year: 365, all: 365 }[s.period];
  return days > 0 && Date.parse(s.since!) > Date.now() - days * 86_400_000;
}

function Report({ s, onUpload }: { s: Listening; onUpload: () => void }) {
  const late = startsLate(s);
  const best = s.topAlbums.find((a) => albumsById.has(a.id));
  const format = s.timeline.unit === "day" ? day : month;
  const genreSum = s.genres.reduce((sum, g) => sum + g.ms, 0);
  const oneDay = s.period === "day"; // за один день історія повна, тож і час справжній
  const tiles = [
    ...(oneDay ? [["Час", duration(s.totalMs)]] : []), ["Прослуховувань", num(s.plays)],
    ["Різних треків", num(s.tracks)], ["Різних артистів", num(s.artists)], ...(oneDay ? [] : [["Днів з музикою", num(s.activeDays)]]),
  ];
  return (
    <div className="space-y-6">
      {late && (
        <section aria-labelledby="partial" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:p-6">
          <h2 id="partial" className="text-lg font-semibold">Це не весь період, а лише історія з {date(s.since!)}</h2>
          <p className="mb-4 mt-1 max-w-[68ch] text-sm text-ink-2">Раніших прослуховувань на сайті немає: Spotify віддає лише останні 50 треків на момент підключення. Щоб побачити весь період, додайте історію з файлів Spotify.</p>
          <HistoryUpload onDone={onUpload} />
        </section>
      )}
      {s.gaps && s.gaps.length > 0 && (
        <section aria-labelledby="gaps" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <h2 id="gaps" className="font-semibold">За {s.gaps.map((g) => (g.from === g.to ? date(g.from) : `${date(g.from)} – ${date(g.to)}`)).join(", ")} дані можуть бути неповні</h2>
          <p className="mt-1 max-w-[68ch] text-sm text-ink-2">Сайт тоді не працював, а Spotify віддає лише останні 50 треків. Пропущене можна додати з файлів історії Spotify в налаштуваннях.</p>
        </section>
      )}
      <div className={cn("grid grid-cols-1 gap-6", best && "lg:grid-cols-[1.3fr_1fr]")}>
      {best && <Favourite album={albumsById.get(best.id)!} top={best} oneDay={oneDay} />}
      <dl className={cn("grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-lg)] border border-line bg-line", !best && "lg:grid-cols-4")}>
        {tiles.map(([label, value]) => (
          <div key={label} className="flex flex-col justify-center bg-surface p-5">
            <dt className="text-sm text-ink-2">{label}</dt>
            <dd className="num mt-1 text-2xl font-semibold md:text-[28px]">{value}</dd>
          </div>
        ))}
      </dl>
      </div>

      {!oneDay && <Panel id="timeline" title={s.timeline.unit === "day" ? "Скільки ви слухали щодня" : "Скільки ви слухали щомісяця"}>
        <Columns accent label={s.timeline.unit === "day" ? "Дата" : "Місяць"}
          rows={s.timeline.points.map((p) => ({ label: format.format(new Date(p.date)), ms: p.ms, note: plays(p.plays) }))} />
      </Panel>}

      {/* items-start: a table opened in one card must not stretch the other */}
      <div className={`grid grid-cols-1 items-start gap-6 ${oneDay ? "" : "lg:grid-cols-2"}`}>
        <Panel id="hours" title="О котрій годині слухаєте">
          <Columns label="Година" rows={s.hours.map((ms, h) => ({ label: `${h}:00`, ms }))} />
        </Panel>
        {!oneDay && <Panel id="weekdays" title="У які дні тижня">
          <Columns label="День" rows={s.weekdays.map((ms, d) => ({ label: weekdays[d], ms }))} />
        </Panel>}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel id="top-tracks" title="Найчастіші треки">
          <TopList rows={s.topTracks.map((t) => ({ ...t, key: `${t.artistId}/${t.title}`, sub: t.artist, to: albumLink(t.albumId) }))} />
        </Panel>
        <Panel id="top-artists" title="Найчастіші артисти">
          <TopList rows={s.topArtists.map((a) => ({ ...a, key: a.id, title: a.name, performer: artistsById.get(a.id), to: `/artist/${a.id}` }))} />
        </Panel>
        {s.topAlbums.length > 0 && (
          <Panel id="top-albums" title="Найчастіші альбоми">
            <TopList rows={s.topAlbums.map((a) => ({ ...a, key: a.id, albumId: a.id, sub: a.artist, to: albumLink(a.id) }))} />
          </Panel>
        )}
        {genreSum > 0 && (
          <Panel id="genres" title="Жанри за часом">
            <BarList wide format={percent} rows={s.genres.map((g) => ({ label: g.tag, value: g.ms / genreSum }))} />
            <p className="mt-4 text-xs text-ink-3">Частка серед 10 головних жанрів періоду.</p>
          </Panel>
        )}
      </div>

      <Panel id="recent" title={oneDay ? "Усе, що ви слухали" : "Останні прослуховування"}>
        <Recent rows={s.recent} />
      </Panel>

      <p className="max-w-[68ch] text-sm text-ink-3">
        Історія зібрана з {date(s.since!)}. Для треків з API час рахуємо за повною довжиною, тож пропущені на середині пісні його трохи завищують; у файлах Spotify час точний.
        {s.estimated > 0 && ` Для ${num(s.estimated)} з ${num(s.plays)} прослуховувань довжина невідома, тому взято середню.`}
      </p>
    </div>
  );
}

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const shift = (day: string, by: number) => new Date(Date.parse(day) + by * 86_400_000).toISOString().slice(0, 10);

function DayPicker({ value, since, onChange }: { value: string; since?: string | null; onChange: (day: string | null) => void }) {
  const today = iso(new Date());
  const name = value === today ? "Сьогодні" : value === shift(today, -1) ? "Вчора" : null;
  const move = (by: number) => { const next = shift(value, by); onChange(next >= today ? null : next); };
  return (
    <div className="mb-6 flex items-center gap-3">
      <Button size="sm" aria-label="Попередній день" disabled={!since || value <= since} onClick={() => move(-1)}><ChevronLeft size={16} aria-hidden="true" /></Button>
      <p className="min-w-40 text-center font-medium" aria-live="polite">{name ? `${name}, ${day.format(new Date(value))}` : date(value)}</p>
      <Button size="sm" aria-label="Наступний день" disabled={value >= today} onClick={() => move(1)}><ChevronRight size={16} aria-hidden="true" /></Button>
    </div>
  );
}

export default function StatsPage() {
  const db = useDb();
  const [period, setPeriod] = useState<Period>("day");
  const [chosen, setChosen] = useState<string | null>(null); // null — сьогодні
  const [state, setState] = useState<{ data: Listening | null; error: string }>({ data: null, error: "" });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!db.signedIn) return;
    let active = true;
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const load = () => api<Listening>(`/analytics/me/listening?period=${period}&tz=${encodeURIComponent(tz)}${period === "day" && chosen ? `&day=${chosen}` : ""}`).then(
      (data) => { if (active) setState({ data, error: "" }); },
      (e: Error) => { if (active) setState((s) => ({ data: s.data?.period === period ? s.data : null, error: e.message })); },
    );
    void load();
    const timer = setInterval(load, 5 * 60_000); // так само часто, як синхронізація зі Spotify
    return () => { active = false; clearInterval(timer); };
  }, [db.signedIn, period, chosen, version]);

  if (!db.signedIn) {
    return <EmptyState icon={<Headphones size={22} />} title="Увійдіть, щоб побачити статистику" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />;
  }
  const { data, error } = state;
  const shownDay = chosen ?? iso(new Date());
  const stale = !data || data.period !== period || (period === "day" && data.date !== shownDay);
  const connected = db.integrations.spotify.connected || db.integrations.lastfm.connected;

  return (
    <div>
      <PageHeader title="Статистика" actions={<Segmented<Period> label="Період" value={period} onChange={setPeriod} options={[...periods]} />}>
        Скільки, що і коли ви слухаєте.
      </PageHeader>
      <Streak />
      {period === "day" && <DayPicker value={shownDay} since={data?.since} onChange={setChosen} />}
      {error && stale ? (
        <p className="text-warning" role="alert">{error}</p>
      ) : stale ? (
        <div className="space-y-6" aria-label="Завантажуємо"><Skeleton className="h-24" /><Skeleton className="h-72" /></div>
      ) : data.plays > 0 ? (
        <Report s={data} onUpload={() => setVersion((v) => v + 1)} />
      ) : data.since ? (
        <EmptyState icon={<Headphones size={22} />} title={period === "day" ? "Цього дня прослуховувань немає" : "За цей період прослуховувань немає"}>{period === "day" ? "Виберіть інший день або довший період." : "Виберіть довший період."}</EmptyState>
      ) : (
        <EmptyState icon={<Headphones size={22} />} title="Прослуховувань ще немає"
          action={!connected && <Link to="/settings"><Button variant="primary">Підключити Spotify чи Last.fm</Button></Link>}>
          {connected ? "Увімкніть щось у Spotify: прослухане з'являється тут протягом кількох хвилин." : "Підключіть Spotify або Last.fm, і тут з'явиться ваша історія."}
        </EmptyState>
      )}
    </div>
  );
}
