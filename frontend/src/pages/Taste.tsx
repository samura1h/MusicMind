import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, FileText, Sparkles } from "lucide-react";
import { albumsById, artistOf, useDb } from "@/api/db";
import { download } from "@/api/client";
import { PageHeader } from "@/components/AppShell";
import { BarList, IndexMeter, TasteRadar } from "@/components/charts";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { useMyCovers } from "@/components/CoverFan";
import { Waveform } from "@/components/Waveform";
import { Recommendations } from "@/components/Recommendations";
import { BestRated, LifeMusic } from "@/components/LifeMusic";
import { TasteFacts } from "@/components/TasteFacts";
import { Avatar, Button, EmptyState, Select, useToast } from "@/components/ui";
import { count, decimal, num, percent } from "@/lib/format";

const GENRES = 8; // стільки рядків видно до «Показати всі жанри»

function diversityWord(d: number) {
  if (d >= 0.85) return "дуже різноманітний";
  if (d >= 0.7) return "різноманітний";
  if (d >= 0.5) return "збалансований";
  return "зосереджений на кількох жанрах";
}

function exportCsv(rows: string[][], name: string) {
  const csv = "\uFEFF" + rows.map((r) => r.map((c) => `"${c.replace(/"/g, '""')}"`).join(";")).join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}

export default function TastePage() {
  const db = useDb();
  const toast = useToast();
  const t = db.taste(db.me.id);
  const covers = useMyCovers();
  const others = db.users.filter((u) => u.id !== db.me.id);
  const [cmp, setCmp] = useState("");
  const [allGenres, setAllGenres] = useState(false);
  const cmpUser = others.find((u) => u.id === cmp);
  const cmpTaste = cmpUser ? db.taste(cmpUser.id) : null;

  if (t.ratingsCount === 0 && t.totalPlays === 0) {
    return (
      <div>
        <PageHeader title="Мій смак" />
        {db.signedIn ? (
          <>
            <EmptyState icon={<Sparkles size={22} />} title="Аналіз з'явиться після першої оцінки" action={<Link to="/"><Button variant="primary">Оцінити альбоми</Button></Link>}>
              Оцініть хоча б один альбом, і тут будуть ваші жанри, різноманітність, мейнстримність і десятиліття. Поки що є лише поради.
            </EmptyState>
            <Recommendations />
          </>
        ) : (
          <EmptyState icon={<Sparkles size={22} />} title="Увійдіть, щоб побачити свій смак" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />
        )}
      </div>
    );
  }

  const [g1, g2] = t.topTags;
  const myRatings = db.ratingsOf(db.me.id);
  const genreSum = t.topTags.reduce((sum, [, v]) => sum + v, 0);

  return (
    <div>
      <PageHeader
        title="Мій смак"
        covers={covers}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => {
              exportCsv([["Альбом", "Артист", "Рік", "Оцінка"], ...myRatings.map((r) => {
                const a = albumsById.get(r.albumId)!;
                return [a.title, artistOf(a).name, a.year ? String(a.year) : "", decimal(r.score, 1)];
              })], "musicmind-ocinky.csv");
              toast("Експорт оцінок завантажено");
            }}><Download size={16} aria-hidden="true" /> Оцінки CSV</Button>
            <Button size="sm" onClick={() => download("/analytics/me/report?format=pdf", "musicmind-rik.pdf").then(() => toast("PDF-звіт завантажено"), (e: Error) => toast(e.message))}><FileText size={16} aria-hidden="true" /> Мій музичний рік, PDF</Button>
          </div>
        }
      >
        {g1 ? <>Найбільше у вашому профілі — <span className="text-ink">{g1[0]}</span>
        {g2 && <> і <span className="text-ink">{g2[0]}</span></>}. Смак {diversityWord(t.diversity)}.</>
          : "Жанрів у профілі ще немає: оцініть ще кілька альбомів, і вони з'являться."}{" "}
        Профіль рахується з {count(t.ratingsCount, ["оцінки", "оцінок", "оцінок"])}
        {t.totalPlays > 0 && <> і {num(t.totalPlays)} прослуховувань</>}
        {db.favouriteArtists.length > 0 && " та вибраних вами виконавців"}.
      </PageHeader>

      <TasteFacts />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.3fr_1fr]">
        <section aria-labelledby="radar" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="radar" className="text-lg font-semibold">Жанровий профіль</h2>
            <Select id="cmp" label="Порівняти з" value={cmp} onChange={setCmp} options={[{ value: "", label: "Без порівняння" }, ...others.map((u) => ({ value: u.id, label: `Порівняти з: ${u.displayName}` }))]} />
          </div>
          <TasteRadar tags={t.topTags} compareTags={cmpTaste?.vector} compareName={cmpUser?.displayName} />
          <div className="flex gap-5 text-sm text-ink-2">
            <span className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-accent" />Ви</span>
            {cmpUser && <span className="inline-flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-series-2" />{cmpUser.displayName}</span>}
          </div>
        </section>

        <div className="grid gap-6">
          <section aria-labelledby="idx" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
            <h2 id="idx" className="text-lg font-semibold">Індекси смаку</h2>
            <div className="mt-5 space-y-6">
              <div>
                <p className="flex items-baseline justify-between"><span className="text-ink-2">Різноманітність</span><span className="num text-xl font-semibold">{decimal(t.diversity)}</span></p>
                <div className="mt-2"><IndexMeter value={t.diversity} left="один жанр" right="усе порівну" /></div>
              </div>
              <div>
                <p className="flex items-baseline justify-between"><span className="text-ink-2">Мейнстримність</span><span className="num text-xl font-semibold">{t.mainstream === null ? "—" : decimal(t.mainstream)}</span></p>
                {t.mainstream === null ? <p className="mt-1 text-sm text-ink-3">Ще збираємо популярність ваших альбомів</p>
                  : <div className="mt-2"><IndexMeter value={t.mainstream} left="андеграунд" right="хіти" /></div>}
              </div>
            </div>
          </section>
          <section aria-labelledby="dist" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
            <h2 id="dist" className="flex items-baseline justify-between text-lg font-semibold">
              Як ви оцінюєте <span className="num text-sm font-normal text-ink-2">середня {decimal(t.avgScore)}</span>
            </h2>
            <div className="mt-6"><Waveform distribution={t.distribution} height={64} /></div>
          </section>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="flex flex-col gap-6">
        <section aria-labelledby="genres" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <h2 id="genres" className="mb-5 flex items-baseline justify-between text-lg font-semibold">
            Усі ваші жанри <span className="num text-sm font-normal text-ink-2">{t.topTags.length}</span>
          </h2>
          <BarList wide accentFirst format={(v) => percent(v)} rows={t.topTags.slice(0, allGenres ? undefined : GENRES).map(([tag, v]) => ({ label: tag, value: v / genreSum }))} />
          {t.topTags.length > GENRES && (
            <div className="mt-4"><Button size="sm" variant="ghost" onClick={() => setAllGenres(!allGenres)}>{allGenres ? "Згорнути" : "Показати всі жанри"}</Button></div>
          )}
        </section>
        <section aria-labelledby="dec" className="rounded-[var(--radius-lg)] border border-line bg-surface flex-1 p-5">
          <h2 id="dec" className="mb-5 text-lg font-semibold">Десятиліття</h2>
          <BarList rows={t.decades.map(([d, n]) => ({ label: `${d}-ті`, value: n }))} accentFirst={false} />
        </section>
        {t.artistPlays.length > 0 && (
          <section aria-labelledby="plays" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
            <h2 id="plays" className="mb-5 text-lg font-semibold">Кого слухаєте найбільше</h2>
            <BarList wide rows={t.artistPlays.map(([name, n]) => ({ label: name, value: n }))} />
          </section>
        )}
        </div>
        <div className="flex flex-col gap-6">
          {t.ratingsCount > 0 && <BestRated />}
          <LifeMusic />
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section aria-labelledby="art" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <h2 id="art" className="mb-5 text-lg font-semibold">Ваші артисти</h2>
          <ol className="space-y-2.5">
            {t.topArtists.slice(0, 6).map((a, i) => (
              <li key={a.id} className="flex items-center gap-3">
                <span className="num w-4 text-right text-sm text-ink-3">{i + 1}</span>
                <span className="w-11 shrink-0"><ArtistPhoto artist={a} /></span>
                <Link to={`/artist/${a.id}`} className="truncate font-medium hover:text-accent">{a.name}</Link>
              </li>
            ))}
          </ol>
        </section>
        <section aria-labelledby="cmpl" className="rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <h2 id="cmpl" className="mb-5 text-lg font-semibold">Збіг смаку з людьми</h2>
          <ul className="space-y-3">
            {others
              .map((u) => ({ u, c: db.compat(db.me.id, u.id) }))
              .sort((a, b) => b.c.score - a.c.score)
              .slice(0, 7)
              .map(({ u, c }) => (
                <li key={u.id} className="flex items-center gap-3">
                  <Avatar user={u} size={30} />
                  <Link to={`/u/${u.username}`} className="flex-1 truncate font-medium hover:text-accent">{u.displayName}</Link>
                  <span className="num font-semibold" title={`Спільних оцінок: ${c.common}`}>{percent(c.score)}</span>
                </li>
              ))}
          </ul>
        </section>
      </div>
      <Recommendations />
    </div>
  );
}
