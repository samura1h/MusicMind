import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowDown, ArrowUp, Trash2, X } from "lucide-react";
import { api } from "@/api/client";
import { albumsById, useDb, usersById } from "@/api/db";
import { useApp } from "@/store/app";
import { Backdrop } from "@/components/Backdrop";
import { CoverFan } from "@/components/CoverFan";
import { AlbumRow } from "@/components/cards";
import { Avatar, Button, ScoreBadge } from "@/components/ui";
import { count } from "@/lib/format";
import NotFound from "./NotFound";

export default function ListPage() {
  const { id = "" } = useParams();
  const db = useDb();
  const run = useApp((s) => s.run);
  const navigate = useNavigate();
  const list = db.lists.find((l) => l.id === id);
  if (!list) return <NotFound />;
  const owner = usersById.get(list.userId)!;
  const mine = owner.id === db.me.id;
  const items = list.items.filter((it) => albumsById.has(it.albumId));

  const save = (next: typeof items) =>
    run(() => api(`/lists/${list.id}/items`, "PUT", next.map((i) => ({ album_id: i.albumId, note: i.note }))));
  const move = (from: number, to: number) => {
    const next = [...items];
    next.splice(to, 0, ...next.splice(from, 1));
    return save(next);
  };
  const remove = async () => {
    if (window.confirm(`Видалити список «${list.title}»?`) && (await run(() => api(`/lists/${list.id}`, "DELETE")))) {
      navigate(`/u/${owner.username}`);
    }
  };

  return (
    <div>
      {items[0] && <Backdrop album={albumsById.get(items[0].albumId)!} page />}
      <div className="flex items-center justify-between gap-8">
      <div className="min-w-0">
      <p className="text-sm text-ink-2">Список · {count(items.length, ["альбом", "альбоми", "альбомів"])}{list.ranked ? " · за місцями" : ""}</p>
      <h1 className="mt-1 text-3xl font-semibold md:text-5xl md:leading-[1.05]">{list.title}</h1>
      <Link to={`/u/${owner.username}`} className="mt-3 inline-flex items-center gap-2 text-ink-2 hover:text-ink">
        <Avatar user={owner} size={24} /> {owner.displayName}
      </Link>
      {list.description && <p className="mt-4 text-ink-2">{list.description}</p>}
      {mine && <div className="mt-4"><Button size="sm" variant="ghost" onClick={remove}><Trash2 size={15} /> Видалити список</Button></div>}
      </div>
      <CoverFan albums={items.map((it) => albumsById.get(it.albumId)!)} />
      </div>
      <ol className="mt-8 divide-y divide-line">
        {items.map((it, i) => (
          <li key={it.albumId}>
            <AlbumRow album={albumsById.get(it.albumId)!} rank={list.ranked ? i + 1 : undefined} right={
              <div className="flex items-center gap-1">
                {db.stats(it.albumId).count > 0 && <ScoreBadge value={db.stats(it.albumId).shown} size="sm" />}
                {mine && <>
                  <Button size="sm" variant="ghost" aria-label="Вище" disabled={i === 0} onClick={() => move(i, i - 1)}><ArrowUp size={15} /></Button>
                  <Button size="sm" variant="ghost" aria-label="Нижче" disabled={i === items.length - 1} onClick={() => move(i, i + 1)}><ArrowDown size={15} /></Button>
                  <Button size="sm" variant="ghost" aria-label="Прибрати зі списку" onClick={() => save(items.filter((x) => x !== it))}><X size={15} /></Button>
                </>}
              </div>
            } />
            {it.note && <p className="-mt-1 mb-3 pl-[4.5rem] text-sm text-ink-3">{it.note}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}
