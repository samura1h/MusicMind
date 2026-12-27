import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { GitCompareArrows, Heart, ListMusic, Star } from "lucide-react";
import { api } from "@/api/client";
import { albumsById, useDb } from "@/api/db";
import type { Review } from "@/api/types";
import { useApp } from "@/store/app";
import { AlbumCard, ReviewCard } from "@/components/cards";
import { Backdrop } from "@/components/Backdrop";
import { TopCard } from "@/components/TopCard";
import { Cover } from "@/components/Cover";
import { NewList } from "@/components/AddToList";
import { Avatar, Button, EmptyState, Segmented, Skeleton } from "@/components/ui";
import { count, date, percent } from "@/lib/format";
import NotFound from "./NotFound";

type Tab = "ratings" | "loved" | "reviews" | "lists";

export default function ProfilePage() {
  const { username = "" } = useParams();
  const db = useDb();
  const user = db.user(username);
  const toggleFollow = useApp((s) => s.toggleFollow);
  const [tab, setTab] = useState<Tab>("ratings");
  if (!user) return <NotFound />;

  const isMe = user.id === db.me.id;
  const ratings = db.ratingsOf(user.id).slice().sort((a, b) => b.score - a.score);
  const loved = user.favorites.filter((id) => albumsById.has(id));
  const reviews = db.reviews.filter((r) => r.userId === user.id);
  const lists = db.lists.filter((l) => l.userId === user.id);
  const compat = isMe || !db.signedIn ? null : db.compat(db.me.id, user.id);
  const isFollowing = db.following.includes(user.id);

  return (
    <div>
      {ratings[0] && <Backdrop key={ratings[0].albumId} album={albumsById.get(ratings[0].albumId)!} page />}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-5">
        <span className="rounded-full shadow-[0_12px_40px_-8px_rgb(0_0_0/0.8)] ring-4 ring-ink/10"><Avatar user={user} size={128} /></span>
        <div className="min-w-56 flex-1">
          <h1 className="break-words text-3xl font-semibold md:text-5xl md:leading-[1.05]">{user.displayName}</h1>
          <p className="mt-1 text-ink-2">@{user.username} · з {date(user.joined)} {user.role !== "user" && <>· {user.role === "admin" ? "адміністратор" : "модератор"}</>}</p>
          {user.bio && <p className="mt-3 max-w-[60ch]">{user.bio}</p>}
          <p className="num mt-4 flex flex-wrap gap-2 text-sm">
            {[count(ratings.length, ["оцінка", "оцінки", "оцінок"]), count(reviews.length, ["рецензія", "рецензії", "рецензій"]), count(lists.length, ["список", "списки", "списків"])]
              .map((text) => <span key={text} className="inline-flex h-8 items-center rounded-full bg-ink/10 px-3">{text}</span>)}
          </p>
        </div>
        {!isMe && (
          <div className="flex flex-wrap gap-2">
            <Button variant={isFollowing ? "secondary" : "primary"} onClick={() => toggleFollow(user.username)} aria-pressed={isFollowing}>
              {isFollowing ? "Ви підписані" : "Підписатися"}
            </Button>
            {db.signedIn && <Link to={`/compare/${user.username}`}><Button><GitCompareArrows size={17} aria-hidden="true" /> Порівняти смаки</Button></Link>}
          </div>
        )}
      </div>

      {compat && (
        <section aria-label="Збіг смаку" className="mt-8 flex flex-wrap items-center gap-x-8 gap-y-3 rounded-[var(--radius-lg)] border border-line bg-surface p-5">
          <p className="num text-4xl font-semibold text-accent">{percent(compat.score)}</p>
          <div className="text-sm">
            <p className="font-medium">Збіг смаку з вами</p>
            <p className="text-ink-2">
              Жанровий профіль схожий на {percent(compat.cosine)}
              {compat.pearson !== null ? <>; оцінки спільних альбомів ({compat.common}) корелюють на {compat.pearson.toFixed(2).replace(".", ",")}</> : <>; спільних оцінок замало ({compat.common} з 5 потрібних), тож рахуємо лише за жанрами</>}.
            </p>
          </div>
        </section>
      )}

      <TopCard key={user.id} user={user} isMe={isMe} />

      <div className="mt-12">
        <Segmented<Tab> label="Розділ профілю" value={tab} onChange={setTab} options={[
          { value: "ratings", label: "Оцінені" }, { value: "loved", label: "Улюблені" }, { value: "reviews", label: "Рецензії" }, { value: "lists", label: "Списки" },
        ]} />
        <div className="mt-6">
          {tab === "ratings" && !ratings.length && <EmptyState icon={<Star size={22} />} title="Оцінених альбомів ще немає" />}
          {tab === "loved" && !loved.length && (
            <EmptyState icon={<Heart size={22} />} title="Улюблених альбомів ще немає">{isMe && "Натисніть «Додати до улюблених» на сторінці альбому."}</EmptyState>
          )}
          {tab === "loved" && loved.length > 0 && (
            <div className="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">
              {loved.map((id) => <AlbumCard key={id} album={albumsById.get(id)!} rating={db.valueOf(user.id, id)} />)}
            </div>
          )}
          {tab === "ratings" && ratings.length > 0 && (
            <div className="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">
              {ratings.map((r) => <AlbumCard key={r.albumId} album={albumsById.get(r.albumId)!} rating={r.score} />)}
            </div>
          )}
          {tab === "reviews" && (reviews.length ? <Reviews username={user.username} /> : <EmptyState icon={<ListMusic size={22} />} title="Рецензій ще немає" />)}
          {tab === "lists" && isMe && <NewList />}
          {tab === "lists" && (lists.length ? (
            <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {lists.map((l) => (
                <li key={l.id}>
                  <Link to={`/list/${l.id}`} className="group flex gap-4 rounded-[var(--radius-lg)] border border-line bg-surface p-4 hover:border-line-strong">
                    <div className="flex w-36 shrink-0 -space-x-8">
                      {l.items.slice(0, 4).map((it, i) => (
                        <div key={it.albumId} className="w-14" style={{ zIndex: 4 - i }}><Cover album={albumsById.get(it.albumId)!} /></div>
                      ))}
                    </div>
                    <div className="min-w-0">
                      <p className="font-semibold group-hover:text-accent">{l.title}</p>
                      <p className="text-sm text-ink-3">{count(l.items.length, ["альбом", "альбоми", "альбомів"])}{l.ranked ? " · рейтинг" : ""}</p>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState icon={<ListMusic size={22} />} title="Списків ще немає" />)}
        </div>
      </div>
    </div>
  );
}

/** Тексти рецензій приходять окремим запитом, коли відкрили вкладку. */
function Reviews({ username }: { username: string }) {
  const [rows, setRows] = useState<Review[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => api<Review[]>(`/users/${username}/reviews`).then((r) => { setRows(r); setFailed(false); }, () => setFailed(true)), [username]);
  useEffect(() => void load(), [load]);
  if (failed && !rows) return <p className="text-warning" role="alert">Не вдалося завантажити рецензії. Оновіть сторінку.</p>;
  if (!rows) return <Skeleton className="h-32 max-w-3xl" />;
  return <div className="max-w-3xl space-y-4">{rows.filter((r) => albumsById.has(r.albumId)).map((r) => <ReviewCard key={r.id} review={r} showAlbum onChange={() => void load()} />)}</div>;
}
