import { useSearchParams } from "react-router-dom";
import { allTags, useDb } from "@/api/db";
import { QuickRate } from "@/components/AlbumRating";
import { Backdrop } from "@/components/Backdrop";
import { AlbumCard, AlbumRow } from "@/components/cards";
import { PageHeader } from "@/components/AppShell";
import { Segmented } from "@/components/ui";
import { EmptyState, ScoreBadge, Select } from "@/components/ui";
import { Waveform } from "@/components/Waveform";
import { count, decimal } from "@/lib/format";
import { genreOptions } from "@/lib/genreFamily";
import { BarChart3 } from "lucide-react";
import { CountryChart } from "@/components/CountryChart";

function MusicMindChart() {
  const [params, setParams] = useSearchParams();
  const genre = params.get("genre") ?? "";
  const decade = params.get("decade") ?? "";
  const db = useDb();
  const decades = [...new Set(db.albums.filter((a) => a.year).map((a) => Math.floor(a.year / 10) * 10))].sort();
  const rows = db.chart({ genre: genre || undefined, decade: decade ? Number(decade) : undefined });
  const update = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
            <Select id="genre" label="Жанр" value={genre} onChange={(v) => update("genre", v)} options={[{ value: "", label: "Усі жанри" }, ...genreOptions(allTags(db.albums))]} />
            <Select id="decade" label="Десятиліття" value={decade} onChange={(v) => update("decade", v)} options={[{ value: "", label: "Усі роки" }, ...decades.map((d) => ({ value: String(d), label: `${d}-ті` }))]} />
      </div>
      <p className="mb-4 max-w-[62ch] text-sm text-ink-2">Порядок — за зваженим рейтингом: альбом із кількома оцінками не обійде класику з сотнями.</p>

      {rows.length === 0 ? (
        <EmptyState icon={<BarChart3 size={22} />} title="За цими фільтрами альбомів немає">Спробуйте інше десятиліття або приберіть жанр.</EmptyState>
      ) : (
        <>
        <ol className="-mx-4 mb-8 flex snap-x scroll-px-4 gap-4 overflow-x-auto px-4 sm:mx-0 sm:grid sm:grid-cols-3 sm:overflow-visible sm:px-0" aria-label="Перша трійка">
          {rows.slice(0, 3).map(({ album, stats }, i) => (
            <li key={album.id} className="relative isolate w-[72%] min-w-0 shrink-0 snap-start sm:w-auto rounded-[var(--radius-lg)] border border-line bg-surface p-5">
              <Backdrop album={album} />
              <p className="num mb-3 text-3xl font-bold">{i + 1}</p>
              <AlbumCard album={album} rating={stats.shown} />
              <div className="mt-3"><QuickRate album={album} /></div>
            </li>
          ))}
        </ol>
        <ol start={4} className="divide-y divide-line">
          {rows.slice(3).map(({ album, stats }, i) => (
            <li key={album.id}>
              <AlbumRow album={album} rank={i + 4} right={
                <div className="flex items-center gap-5">
                  <div className="hidden w-32 lg:block"><Waveform distribution={stats.distribution} mine={db.myScore(album.id)} height={32} compact /></div>
                  <div className="hidden sm:block"><QuickRate album={album} /></div>
                  <div className="hidden text-right text-sm xl:block">
                    <p className="num text-ink-2">середня {decimal(stats.avg)}</p>
                    <p className="num text-ink-3">{count(stats.count, ["оцінка", "оцінки", "оцінок"])}</p>
                  </div>
                  <ScoreBadge value={stats.shown} />
                </div>
              } />
            </li>
          ))}
        </ol>
        </>
      )}
    </div>
  );
}

export default function ChartsPage() {
  const [params, setParams] = useSearchParams();
  const top = useDb().chart({})[0]?.album;
  // Посилання з жанром веде одразу в чарт MusicMind
  const tab = params.get("tab") ?? (params.get("genre") ? "local" : "country");
  return (
    <div>
      <PageHeader title="Чарти" glow={top} />
      <div className="mb-6">
        <Segmented label="Який чарт" value={tab} onChange={(v) => setParams({ tab: v }, { replace: true })}
          options={[{ value: "country", label: "За країнами" }, { value: "local", label: "Оцінки MusicMind" }]} />
      </div>
      {tab === "country" ? <CountryChart /> : <MusicMindChart />}
    </div>
  );
}
