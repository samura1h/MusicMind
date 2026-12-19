import { useSearchParams } from "react-router-dom";
import { allTags, useDb } from "@/api/db";
import { AlbumRow } from "@/components/cards";
import { PageHeader } from "@/components/AppShell";
import { Segmented } from "@/components/ui";
import { EmptyState, ScoreBadge, Select } from "@/components/ui";
import { Waveform } from "@/components/Waveform";
import { count, decimal } from "@/lib/format";
import { BarChart3 } from "lucide-react";
import { CountryChart } from "@/components/CountryChart";

const decades = [1970, 1980, 1990, 2000, 2010];

function MusicMindChart() {
  const [params, setParams] = useSearchParams();
  const genre = params.get("genre") ?? "";
  const decade = params.get("decade") ?? "";
  const db = useDb();
  const rows = db.chart({ genre: genre || undefined, decade: decade ? Number(decade) : undefined });
  const update = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
            <Select id="genre" label="Жанр" value={genre} onChange={(v) => update("genre", v)} options={[{ value: "", label: "Усі жанри" }, ...allTags(db.albums).map((t) => ({ value: t, label: t }))]} />
            <Select id="decade" label="Десятиліття" value={decade} onChange={(v) => update("decade", v)} options={[{ value: "", label: "Усі роки" }, ...decades.map((d) => ({ value: String(d), label: `${d}-ті` }))]} />
      </div>
      <p className="mb-4 max-w-[62ch] text-sm text-ink-2">Порядок — за зваженим рейтингом: альбом із кількома оцінками не обійде класику з сотнями.</p>

      {rows.length === 0 ? (
        <EmptyState icon={<BarChart3 size={22} />} title="За цими фільтрами альбомів немає">Спробуйте інше десятиліття або приберіть жанр.</EmptyState>
      ) : (
        <ol className="divide-y divide-line">
          {rows.map(({ album, stats }, i) => (
            <li key={album.id}>
              <AlbumRow album={album} rank={i + 1} right={
                <div className="flex items-center gap-5">
                  <div className="hidden w-40 lg:block"><Waveform distribution={stats.distribution} mine={db.myScore(album.id)} height={32} compact /></div>
                  <div className="hidden text-right text-sm sm:block">
                    <p className="num text-ink-2">середня {decimal(stats.avg)}</p>
                    <p className="num text-ink-3">{count(stats.count, ["оцінка", "оцінки", "оцінок"])}</p>
                  </div>
                  <ScoreBadge value={stats.weighted} />
                </div>
              } />
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export default function ChartsPage() {
  const [params, setParams] = useSearchParams();
  // Посилання з жанром веде одразу в чарт MusicMind
  const tab = params.get("tab") ?? (params.get("genre") ? "local" : "country");
  return (
    <div>
      <PageHeader title="Чарти" />
      <div className="mb-6">
        <Segmented label="Який чарт" value={tab} onChange={(v) => setParams({ tab: v }, { replace: true })}
          options={[{ value: "country", label: "За країнами" }, { value: "local", label: "Оцінки MusicMind" }]} />
      </div>
      {tab === "country" ? <CountryChart /> : <MusicMindChart />}
    </div>
  );
}
