import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, Disc3, Headphones, MessageCircle, Star } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import type { Notification } from "@/api/types";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { Button, EmptyState, ScoreBadge, Skeleton } from "@/components/ui";
import { cn } from "@/lib/cn";
import { date, time } from "@/lib/format";

const icons = { rating: Star, reply: MessageCircle, release: Disc3, round: Headphones };

function Row({ item }: { item: Notification }) {
  const Icon = icons[item.kind];
  const who = item.actor && <Link to={`/u/${item.actor.username}`} className="font-medium text-ink hover:underline">{item.actor.displayName}</Link>;
  const to = item.album ? `/album/${item.album.id}` : "/";
  const album = item.album && <Link to={to} className="font-medium text-ink hover:text-accent">{item.album.title}</Link>;
  return (
    <li className={cn("flex items-start gap-4 p-4", !item.read && "bg-accent-soft")}>
      <Link to={to} tabIndex={-1} aria-hidden="true" className="w-12 shrink-0">
        {item.album?.coverUrl ? <img src={item.album.coverUrl} alt="" loading="lazy" className="aspect-square w-full rounded-[var(--radius-xs)] object-cover" />
          : <span className="grid aspect-square w-full place-items-center rounded-[var(--radius-xs)] bg-raised text-ink-3"><Icon size={20} /></span>}
      </Link>
      <div className="min-w-0 flex-1 text-sm text-ink-2">
        <p className="break-words">
          {item.kind === "rating" && <>{who} · оцінка вашого улюбленого {album}</>}
          {item.kind === "reply" && <>{who} · відповідь на вашу рецензію на {album}</>}
          {item.kind === "release" && <>Новий альбом: {album}, {item.album?.artist}</>}
          {item.kind === "round" && <>Підбір оновлено: <Link to="/" className="font-medium text-ink hover:text-accent">нові альбоми для оцінки</Link></>}
        </p>
        {item.text && <p className="mt-1 line-clamp-2 max-w-[68ch] break-words text-ink">{item.text}</p>}
        <p className="mt-1 flex items-center gap-1.5 text-xs text-ink-3"><Icon size={13} aria-hidden="true" /> {date(item.date)}{item.kind === "round" && `, ${time(item.date)}`}{!item.read && " · нове"}</p>
      </div>
      {item.score !== null && <ScoreBadge value={item.score} size="sm" />}
    </li>
  );
}

export default function NotificationsPage() {
  const { signedIn } = useDb();
  const [items, setItems] = useState<Notification[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!signedIn) return;
    let active = true;
    api<{ unread: number; items: Notification[] }>("/notifications").then(async (answer) => {
      if (!active) return;
      setItems(answer.items); // нові лишаються виділеними, доки сторінка відкрита
      if (answer.unread) await api("/notifications/read", "POST");
      useApp.setState({ unread: 0 });
    }).catch((e: Error) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [signedIn]);

  if (!signedIn) return <EmptyState icon={<Bell size={22} />} title="Увійдіть, щоб побачити сповіщення" action={<Link to="/login"><Button variant="primary">Увійти</Button></Link>} />;
  return (
    <div>
      <PageHeader title="Сповіщення">Оцінки друзів вашим улюбленим альбомам, відповіді на рецензії, нові альбоми ваших артистів і нові підбори для оцінки.</PageHeader>
      {error && !items ? <p className="text-warning" role="alert">{error}</p>
        : !items ? <Skeleton className="h-40" />
        : items.length === 0 ? <EmptyState icon={<Bell size={22} />} title="Сповіщень ще немає">Підпишіться на друзів і оцініть улюблені альбоми, тоді тут з'являться новини.</EmptyState>
        : <ul className="max-w-3xl divide-y divide-line overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface">{items.map((n) => <Row key={n.id} item={n} />)}</ul>}
    </div>
  );
}
