import { Link, useParams } from "react-router-dom";
import { GitCompareArrows } from "lucide-react";
import { albumsById, artistOf, useDb } from "@/api/db";
import type { Album, User } from "@/api/types";
import { PageHeader } from "@/components/AppShell";
import { Cover } from "@/components/Cover";
import { AlbumCard } from "@/components/cards";
import { Avatar, Button, EmptyState, ScoreBadge } from "@/components/ui";
import { count, decimal, percent, score as fmt } from "@/lib/format";
import NotFound from "./NotFound";

interface Pair { album: Album; mine: number; theirs: number }

function PairList({ rows, other }: { rows: Pair[]; other: User }) {
  return (
    <ul className="divide-y divide-line">
      {rows.map(({ album, mine, theirs }) => (
        <li key={album.id} className="flex items-center gap-3 py-2.5">
          <Link to={`/album/${album.id}`} tabIndex={-1} aria-hidden="true" className="w-12 shrink-0"><Cover album={album} /></Link>
          <div className="min-w-0 flex-1 text-sm">
            <Link to={`/album/${album.id}`} className="block truncate font-medium hover:text-accent">{album.title}</Link>
            <p className="truncate text-ink-3">{artistOf(album).name}</p>
          </div>
          <ScoreBadge value={mine} size="sm" label={`Ви: ${fmt(mine)}`} />
          <ScoreBadge value={theirs} size="sm" label={`${other.displayName}: ${fmt(theirs)}`} />
        </li>
      ))}
    </ul>
  );
}

function Panel({ id, title, other, rows, empty }: { id: string; title: string; other: User; rows: Pair[]; empty: string }) {
  return (
    <section aria-labelledby={id} className="min-w-0 rounded-[var(--radius-lg)] border border-line bg-surface p-5">
      <div className="mb-2 flex items-end justify-between gap-3">
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        {rows.length > 0 && (
          <div aria-hidden="true" className="flex shrink-0 gap-3 text-xs text-ink-3">
            <span className="w-9 text-center">Ви</span><span className="w-9 truncate text-center">{other.displayName}</span>
          </div>
        )}
      </div>
      {rows.length ? <PairList rows={rows} other={other} /> : <p className="text-sm text-ink-2">{empty}</p>}
    </section>
  );
}

export default function ComparePage() {
  const { username = "" } = useParams();
  const db = useDb();
  const other = db.user(username);
  if (!other) return <NotFound />;
  if (!db.signedIn) {
    return <EmptyState icon={<GitCompareArrows size={22} />} title="Увійдіть, щоб порівняти смаки" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />;
  }
  if (other.id === db.me.id) return <EmptyState icon={<GitCompareArrows size={22} />} title="Це ви">Відкрийте профіль друга й натисніть «Порівняти смаки».</EmptyState>;

  const mineAll = db.ratingsOf(db.me.id), theirsAll = db.ratingsOf(other.id);
  const theirs = new Map(theirsAll.map((r) => [r.albumId, r.score]));
  const mine = new Set(mineAll.map((r) => r.albumId));
  const common: Pair[] = mineAll.flatMap((r) => (theirs.has(r.albumId) ? [{ album: albumsById.get(r.albumId)!, mine: r.score, theirs: theirs.get(r.albumId)! }] : []));
  const gap = (p: Pair) => Math.abs(p.mine - p.theirs);
  const agreed = common.filter((p) => gap(p) <= 0.5).sort((a, b) => b.mine + b.theirs - a.mine - a.theirs || gap(a) - gap(b));
  const argued = common.filter((p) => gap(p) >= 1).sort((a, b) => gap(b) - gap(a));
  const compat = db.compat(db.me.id, other.id);

  // Разом: альбоми, які радимо обом. Порядок — за тим, кому з двох вони пасують менше
  const forOther = new Map(db.recommendations(other.id).map((r) => [r.album.id, r.score]));
  const together = db.recommendations(db.me.id)
    .flatMap((r) => (forOther.has(r.album.id) ? [{ album: r.album, fit: Math.min(r.score, forOther.get(r.album.id)!) }] : []))
    .sort((a, b) => b.fit - a.fit).slice(0, 5);
  const loved = theirsAll.filter((r) => r.score >= 4 && !mine.has(r.albumId)).sort((a, b) => b.score - a.score).slice(0, 5);

  return (
    <div>
      <PageHeader title={`Ви і ${other.displayName}`} glow={agreed[0]?.album}
        actions={<Link to={`/u/${other.username}`} className="flex items-center gap-2 text-sm text-ink-2 hover:text-ink"><Avatar user={other} size={32} /> Профіль</Link>}>
        {common.length ? `${count(common.length, ["спільний альбом", "спільні альбоми", "спільних альбомів"])}, оцінки різняться в середньому на ${decimal(common.reduce((s, p) => s + gap(p), 0) / common.length, 1)}.` : "Спільних оцінених альбомів ще немає."}
      </PageHeader>

      <section aria-label="Збіг смаку" className="flex flex-wrap items-center gap-x-8 gap-y-2 rounded-[var(--radius-lg)] border border-line bg-surface p-5">
        <p className="num text-4xl font-semibold text-accent">{percent(compat.score)}</p>
        <div className="text-sm">
          <p className="font-medium">Збіг смаку</p>
          <p className="text-ink-2">Жанрові профілі схожі на {percent(compat.cosine)}{common.length > 0 && <>; в {agreed.length} з {common.length} спільних альбомів оцінки майже однакові</>}.</p>
        </div>
      </section>

      {common.length > 0 && (
        <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <Panel id="agreed" title="Тут ви згодні" other={other} rows={agreed.slice(0, 8)} empty="Жодної близької оцінки. Є про що поговорити." />
          <Panel id="argued" title="Тут сперечаєтесь" other={other} rows={argued.slice(0, 8)} empty="Жоден альбом не розвів вас більше ніж на бал." />
        </div>
      )}

      {together.length > 0 && (
        <section aria-labelledby="together" className="mt-12">
          <h2 id="together" className="text-xl font-semibold">Послухайте разом</h2>
          <p className="mb-4 mt-1 text-sm text-ink-2">Жоден з вас цього ще не чув, а жанри близькі обом.</p>
          <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">{together.map(({ album }) => <AlbumCard key={album.id} album={album} />)}</div>
        </section>
      )}
      {loved.length > 0 && (
        <section aria-labelledby="loved" className="mt-12">
          <h2 id="loved" className="text-xl font-semibold">{other.displayName} радить вам</h2>
          <p className="mb-4 mt-1 text-sm text-ink-2">Високі оцінки альбомам, які ви ще не оцінювали.</p>
          <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">{loved.map((r) => <AlbumCard key={r.albumId} album={albumsById.get(r.albumId)!} rating={r.score} />)}</div>
        </section>
      )}
    </div>
  );
}
