import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import { albumsById, artistOf, useDb } from "@/api/db";
import { BirthDateInput } from "@/components/BirthDateInput";
import { BarList } from "@/components/charts";
import { Cover } from "@/components/Cover";
import { Button, Label, useToast } from "@/components/ui";
import { decimal, percent } from "@/lib/format";
import { useApp } from "@/store/app";

const card = "rounded-[var(--radius-lg)] border border-line bg-surface p-5";
const AGES: [string, number, number][] = [["До вас", -Infinity, -1], ["0–12 років", 0, 12], ["13–19 років", 13, 19], ["20–29 років", 20, 29], ["Від 30 років", 30, Infinity]];

/** Найвищі оцінки людини. */
export function BestRated() {
  const db = useDb();
  const best = db.ratingsOf(db.me.id).sort((a, b) => b.score - a.score || b.date.localeCompare(a.date)).slice(0, 4);
  return (
    <section aria-labelledby="best" className={card}>
      <h2 id="best" className="mb-4 text-lg font-semibold">Ваші найвищі оцінки</h2>
      <ul className="grid grid-cols-4 gap-3">
        {best.map((r) => {
          const album = albumsById.get(r.albumId)!;
          return (
            <li key={r.albumId} className="min-w-0">
              <Link to={`/album/${album.id}`} className="group block" title={`${album.title}, ${artistOf(album).name}`}>
                <Cover album={album} />
                <span className="mt-2 block truncate text-sm group-hover:text-accent">{album.title}</span>
                <span className="num block text-sm text-ink-2">{decimal(r.score, 1)}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function AskBirthDate() {
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    if (await run(() => api("/users/me", "PATCH", { birth_date: value }))) toast("Дату народження збережено");
    setBusy(false);
  };
  return (
    <>
      <p className="mt-1 text-sm text-ink-2">Вкажіть дату народження, і тут з’явиться, скільки вам було, коли виходили ваші альбоми, і що вийшло у ваш рік. Це необов’язково, дату бачите лише ви.</p>
      <form onSubmit={save} className="mt-4 flex flex-wrap items-end gap-3">
        <div className="w-48"><Label htmlFor="birth">Дата народження</Label><BirthDateInput id="birth" required value={value} onChange={(e) => setValue(e.target.value)} /></div>
        <Button type="submit" disabled={!value || busy}>Зберегти</Button>
      </form>
    </>
  );
}

/** Оцінені альбоми поруч із віком людини. Рахуємо за роками, без місяців. */
export function LifeMusic() {
  const db = useDb();
  const birthDate = useApp((s) => s.data?.me?.birthDate);
  const born = birthDate ? Number(birthDate.slice(0, 4)) : 0;
  const rated = db.ratingsOf(db.me.id).map((r) => albumsById.get(r.albumId)!).filter((a) => a.year);
  const ages = rated.map((a) => a.year - born);
  const rows = AGES.map(([label, from, to]) => ({ label, value: ages.filter((x) => x >= from && x <= to).length })).filter((r) => r.value);
  const older = ages.filter((x) => x < 0).length;
  const peers = db.albums.filter((a) => a.year === born)
    .sort((a, b) => db.stats(b.id).count - db.stats(a.id).count || a.title.localeCompare(b.title)).slice(0, 3);

  return (
    <section aria-labelledby="life" className={`flex-1 ${card}`}>
      <h2 id="life" className="text-lg font-semibold">Музика вашого життя</h2>
      {!birthDate ? <AskBirthDate /> : (
        <>
          <p className="mb-4 mt-1 text-sm text-ink-2">
            {!rated.length ? "Оцініть альбоми, і побачите, скільки вам було, коли вони виходили."
              : older ? <><span className="num text-ink">{percent(older / rated.length)}</span> оцінених альбомів старші за вас. Скільки вам було, коли вони виходили:</>
              : "Усі оцінені альбоми вийшли вже за вашого життя. Скільки вам було:"}
          </p>
          <BarList rows={rows} accentFirst={false} />
          <p className="mt-4 border-t border-line pt-4 text-sm text-ink-2">
            {peers.length ? <>Ваші ровесники, <span className="num">{born}</span> рік: {peers.map((a, i) => (
              <span key={a.id}>{i > 0 && ", "}<Link to={`/album/${a.id}`} className="font-medium text-ink hover:text-accent">{a.title}</Link> ({artistOf(a).name})</span>
            ))}.</> : <>Альбомів <span className="num">{born}</span> року в каталозі ще немає.</>}
          </p>
        </>
      )}
    </section>
  );
}
