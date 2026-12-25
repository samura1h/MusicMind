import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarHeart, Download } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import { PageHeader } from "@/components/AppShell";
import { Button, EmptyState, Segmented, Select, Skeleton, useToast } from "@/components/ui";
import { count, decimal, percent, score as fmt } from "@/lib/format";
import { CARD_HEIGHT, CARD_WIDTH, saveCanvas } from "@/lib/topCard";
import { drawYearCard, type YearCardData } from "@/lib/yearCard";

interface Summary {
  year: number; ratings: number; avgScore: number; plays: number;
  albums: { id: string; title: string; artist: string; coverUrl: string | null; score: number | null; plays: number }[];
  artists: { id: string; name: string; imageUrl: string | null; plays: number }[];
  genres: { tag: string; share: number }[];
}
type Kind = "album" | "artist" | "genre" | "score";
const kinds = [
  { value: "album", label: "Альбом" }, { value: "artist", label: "Артист" }, { value: "genre", label: "Жанр" }, { value: "score", label: "Бал" },
] as const;
const plays = (n: number) => count(n, ["прослуховування", "прослуховування", "прослуховувань"]);
const ratings = (n: number) => count(n, ["оцінка", "оцінки", "оцінок"]);

/** Що намалювати на картці; null — даних для неї за рік немає. */
function cardOf(s: Summary, kind: Kind, username: string): YearCardData | null {
  const base = { year: s.year, username, coverUrls: s.albums.map((a) => a.coverUrl) };
  const [album] = s.albums, [artist] = s.artists, [genre] = s.genres;
  if (kind === "album") {
    return album ? { ...base, title: "Альбом року", main: album.title, sub: `${album.artist} · бал ${fmt(album.score ?? 0)}`,
      rows: s.albums.slice(1).map((a) => ({ title: `${a.title}, ${a.artist}`, value: fmt(a.score ?? 0) })) } : null;
  }
  if (kind === "artist") {
    return artist ? { ...base, title: "Артист року", main: artist.name, sub: artist.plays ? plays(artist.plays) : "За вашими оцінками",
      coverUrls: [artist.imageUrl ?? s.albums.find((a) => a.artist === artist.name)?.coverUrl ?? null, ...base.coverUrls], round: true,
      rows: s.artists.slice(1).map((a) => ({ title: a.name, value: a.plays ? String(a.plays) : "" })) } : null;
  }
  if (kind === "genre") {
    return genre ? { ...base, title: "Жанр року", figure: percent(genre.share), main: genre.tag, sub: "Частка вашого смаку за рік",
      rows: s.genres.slice(1).map((g) => ({ title: g.tag, value: percent(g.share) })) } : null;
  }
  return s.ratings ? { ...base, title: "Середній бал", figure: decimal(s.avgScore), main: ratings(s.ratings), sub: s.plays ? plays(s.plays) : "за рік",
    rows: s.albums.slice(0, 4).map((a) => ({ title: `${a.title}, ${a.artist}`, value: fmt(a.score ?? 0) })) } : null;
}

export default function YearPage() {
  const db = useDb();
  const now = new Date().getFullYear();
  const [year, setYear] = useState(now);
  const [kind, setKind] = useState<Kind>("album");
  const [state, setState] = useState<{ data: Summary | null; error: string }>({ data: null, error: "" });

  useEffect(() => {
    if (!db.signedIn) return;
    let active = true;
    api<Summary>(`/analytics/me/year?year=${year}`).then(
      (data) => { if (active) setState({ data, error: "" }); }, (e: Error) => { if (active) setState({ data: null, error: e.message }); });
    return () => { active = false; };
  }, [db.signedIn, year]);

  if (!db.signedIn) return <EmptyState icon={<CalendarHeart size={22} />} title="Увійдіть, щоб побачити підсумки року" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />;
  const first = Math.min(now, ...db.ratingsOf(db.me.id).map((r) => Number(r.date.slice(0, 4))));
  const years = Array.from({ length: now - first + 1 }, (_, i) => now - i);
  const data = state.data?.year === year ? state.data : null;
  const card = data && cardOf(data, kind, db.me.username);

  return (
    <div>
      <PageHeader title="Підсумки року" actions={years.length > 1 && <Select id="year" label="Рік" value={String(year)} onChange={(v) => setYear(Number(v))} options={years.map((y) => ({ value: String(y), label: String(y) }))} />}>
        {year === now ? `${year} рік ще триває, тож підсумки зміняться разом з вашими оцінками.` : `Ваша музика у ${year} році.`}
      </PageHeader>
      <Segmented<Kind> label="Картка" value={kind} onChange={setKind} options={[...kinds]} />
      <div className="mt-6">
        {state.error && !data ? <p className="text-warning" role="alert">{state.error}</p>
          : !data ? <Skeleton className="aspect-[9/16] w-full max-w-[400px]" />
          : !card ? <EmptyState icon={<CalendarHeart size={22} />} title="Для цієї картки бракує даних">Оцініть кілька альбомів, і вона з'явиться.</EmptyState>
          : <YearCard card={card} />}
      </div>
    </div>
  );
}

function YearCard({ card }: { card: YearCardData }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const source = useMemo(() => JSON.stringify(card), [card]);
  const [drawn, setDrawn] = useState("");
  const toast = useToast();
  useEffect(() => {
    let active = true;
    drawYearCard(canvas.current!, JSON.parse(source) as YearCardData, () => !active).then(
      () => { if (active) setDrawn(source); }, () => { if (active) toast("Не вдалося намалювати картку"); });
    return () => { active = false; };
  }, [source, toast]);
  const ready = drawn === source;
  const label = `${card.title} ${card.year}: ${card.figure ? `${card.figure}, ` : ""}${card.main}, ${card.sub}`;
  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[400px_1fr] lg:gap-12">
      <div className="w-full max-w-[400px]">
        <canvas ref={canvas} width={CARD_WIDTH} height={CARD_HEIGHT} role="img" aria-label={label} aria-busy={!ready}
          className={`block h-auto w-full rounded-[var(--radius-lg)] bg-surface transition-opacity duration-200 ${ready ? "" : "opacity-40"}`} />
        <Button variant="primary" className="mt-4 w-full" disabled={!ready}
          onClick={() => void saveCanvas(canvas.current!, `musicmind-${card.year}-${card.username}.png`).then((ok) => { if (!ok) toast("Не вдалося зберегти фото"); })}>
          <Download size={17} aria-hidden="true" /> {ready ? "Зберегти фото" : "Малюємо картку…"}
        </Button>
      </div>
      {card.rows.length > 0 && (
        <section aria-labelledby="also" className="hidden max-w-md lg:block">
          <h2 id="also" className="mb-2 font-semibold">{card.title === "Середній бал" ? "Найвищі оцінки" : "Наступні місця"}</h2>
          <ol className="divide-y divide-line text-sm">
            {card.rows.map((r) => <li key={r.title} className="flex justify-between gap-4 py-2.5"><span className="min-w-0 truncate">{r.title}</span><span className="num text-ink-2">{r.value}</span></li>)}
          </ol>
        </section>
      )}
    </div>
  );
}
