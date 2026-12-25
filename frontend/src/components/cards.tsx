import { useState } from "react";
import { Link } from "react-router-dom";
import { Heart, Flag, MessageCircle, Trash2 } from "lucide-react";
import type { Album, Review } from "@/api/types";
import { artistOf, albumsById, useDb, usersById } from "@/api/db";
import { useApp } from "@/store/app";
import { Cover } from "./Cover";
import { Playable } from "./Player";
import { Replies } from "./Replies";
import { Avatar, ScoreBadge, useToast } from "./ui";
import { count, date, score as fmt, year } from "@/lib/format";
import { cn } from "@/lib/cn";

/** Картка альбому для сіток: обкладинка, назва, артист, рік і зважений рейтинг. */
export function AlbumCard({ album, rating, mine, caption }: {
  album: Album; rating?: number; mine?: number; caption?: string;
}) {
  const artist = artistOf(album);
  return (
    <Playable album={album}>
    <Link to={`/album/${album.id}`} className="block min-w-0 rounded-[var(--radius-sm)] focus-visible:outline-offset-4">
      <div className="relative">
        <Cover album={album} className="transition-transform duration-300 [transition-timing-function:var(--ease-out)] group-hover:-translate-y-0.5" />
        {Boolean(rating) && (
          <span className="absolute bottom-2 right-2"><ScoreBadge value={rating!} size="sm" label={`Рейтинг ${fmt(rating!)}`} /></span>
        )}
      </div>
      <div className="mt-2.5 min-w-0">
        <p className="truncate font-medium text-ink group-hover:text-accent">{album.title}</p>
        <p className="truncate text-sm text-ink-2">
          {artist.name} · <span className="num">{year(album.year)}</span>
        </p>
        {album.tags[0] && <p className="truncate text-xs text-ink-3">{album.tags[0].tag}</p>}
        {mine !== undefined && <p className="num mt-0.5 text-xs text-ink-3">Ваш бал {fmt(mine)}</p>}
        {caption && <p className="mt-0.5 line-clamp-2 text-xs text-ink-3">{caption}</p>}
      </div>
    </Link>
    </Playable>
  );
}

/** Рядок альбому для списків і чартів. */
export function AlbumRow({ album, rank, right }: { album: Album; rank?: number; right?: React.ReactNode }) {
  return (
    <div className="flex items-center gap-4 py-3">
      {rank !== undefined && <span className="num w-7 shrink-0 text-right text-lg font-semibold text-ink-3">{rank}</span>}
      <Playable album={album} size="sm" className="w-14 shrink-0"><Link to={`/album/${album.id}`} className="block"><Cover album={album} /></Link></Playable>
      <div className="min-w-0 flex-1">
        <Link to={`/album/${album.id}`} className="block truncate font-medium hover:text-accent">{album.title}</Link>
        <Link to={`/artist/${album.artistId}`} className="block truncate text-sm text-ink-2 hover:text-ink">
          {artistOf(album).name} <span className="text-ink-3">· <span className="num">{year(album.year)}</span>{album.tags[0] && ` · ${album.tags[0].tag}`}</span>
        </Link>
      </div>
      {right}
    </div>
  );
}

/** Рецензія. showAlbum — для стрічки та профілю, де альбом треба назвати. */
export function ReviewCard({ review, showAlbum, onChange }: { review: Review; showAlbum?: boolean; onChange?: () => void }) {
  const user = usersById.get(review.userId)!;
  const album = albumsById.get(review.albumId)!;
  const db = useDb();
  const { liked } = review;
  const [open, setOpen] = useState(false);
  const removeReview = useApp((s) => s.removeReview);
  const report = useApp((s) => s.report);
  const toggleLike = useApp((s) => s.toggleLike);
  const toast = useToast();

  return (
    <article className="rounded-[var(--radius-md)] border border-line bg-surface p-5">
      <header className="flex items-start gap-3">
        {showAlbum ? (
          <Link to={`/album/${album.id}`} className="w-12 shrink-0"><Cover album={album} /></Link>
        ) : (
          <Avatar user={user} size={36} />
        )}
        <div className="min-w-0 flex-1">
          {showAlbum && (
            <Link to={`/album/${album.id}`} className="block truncate font-medium hover:text-accent">
              {album.title} <span className="font-normal text-ink-2">— {artistOf(album).name}</span>
            </Link>
          )}
          <p className="text-sm text-ink-2">
            <Link to={`/u/${user.username}`} className="font-medium text-ink hover:underline">{user.displayName}</Link>
            <span className="text-ink-3"> · {date(review.date)}{review.hidden && " · приховано модератором"}</span>
          </p>
        </div>
        <ScoreBadge value={db.valueOf(review.userId, review.albumId) ?? review.score} size="sm" />
      </header>
      {review.title && <h3 className="mt-4 text-[17px] font-semibold leading-snug">{review.title}</h3>}
      <p className={cn("max-w-[68ch] text-ink-2 leading-relaxed whitespace-pre-line break-words", review.title ? "mt-1.5" : "mt-4")}>{review.body}</p>
      <footer className="mt-4 flex flex-wrap items-center gap-1 text-sm">
        <button
          onClick={async () => { if (await toggleLike(review.id)) onChange?.(); }}
          aria-pressed={liked}
          className={cn("pressable inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] px-2.5", liked ? "text-accent" : "text-ink-2 hover:bg-raised hover:text-ink")}
        >
          <Heart size={16} fill={liked ? "currentColor" : "none"} aria-hidden="true" />
          <span className="num">{review.likes}</span>
          <span className="sr-only">{liked ? "Прибрати вподобання" : "Вподобати"}</span>
        </button>
        <button
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="pressable inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] px-2.5 text-ink-2 hover:bg-raised hover:text-ink"
        >
          <MessageCircle size={16} aria-hidden="true" /> {review.replies ? count(review.replies, ["відповідь", "відповіді", "відповідей"]) : "Відповісти"}
        </button>
        {review.userId === db.me.id ? (
          <button
            onClick={async () => {
              if (window.confirm("Видалити рецензію? Ваша оцінка альбому залишиться.") && (await removeReview(review.id))) { toast("Рецензію видалено"); onChange?.(); }
            }}
            className="pressable inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] px-2.5 text-ink-3 hover:bg-raised hover:text-ink-2"
          >
            <Trash2 size={15} aria-hidden="true" /> Видалити
          </button>
        ) : (
          <button
            onClick={async () => {
              const reason = window.prompt("Чому ви скаржитесь на цю рецензію?")?.trim();
              if (reason && reason.length >= 3 && (await report(review.id, reason))) toast("Скаргу надіслано модераторам");
            }}
            className="pressable inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] px-2.5 text-ink-3 hover:bg-raised hover:text-ink-2"
          >
            <Flag size={15} aria-hidden="true" /> Поскаржитися
          </button>
        )}
      </footer>
      {open && <Replies review={review} onChange={onChange} />}
    </article>
  );
}
