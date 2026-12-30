import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, Headphones, UserPlus } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import type { Notification } from "@/api/types";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { Button, EmptyState, Skeleton } from "@/components/ui";
import { cn } from "@/lib/cn";
import { date, time } from "@/lib/format";

const icons = { follow: UserPlus, round: Headphones };

function Row({ item }: { item: Notification }) {
  const Icon = icons[item.kind];
  return (
    <li className={cn("flex items-start gap-4 p-4", !item.read && "bg-accent-soft")}>
      <span aria-hidden="true" className="grid h-12 w-12 shrink-0 place-items-center rounded-[var(--radius-xs)] bg-raised text-ink-3"><Icon size={20} /></span>
      <div className="min-w-0 flex-1 text-sm text-ink-2">
        <p className="break-words">
          {item.kind === "follow" && item.actor && <><Link to={`/u/${item.actor.username}`} className="font-medium text-ink hover:underline">{item.actor.displayName}</Link> · нова підписка на вас</>}
          {item.kind === "round" && <>Підбір оновлено: <Link to="/" className="font-medium text-ink hover:text-accent">нові альбоми для оцінки</Link></>}
        </p>
        <p className="mt-1 text-xs text-ink-3">{date(item.date)}, {time(item.date)}{!item.read && " · нове"}</p>
      </div>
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
      <PageHeader title="Сповіщення">Хто на вас підписався і коли з'явився новий підбір для оцінки.</PageHeader>
      {error && !items ? <p className="text-warning" role="alert">{error}</p>
        : !items ? <Skeleton className="h-40" />
        : items.length === 0 ? <EmptyState icon={<Bell size={22} />} title="Сповіщень ще немає">Тут з'являться нові підписники й нові підбори для оцінки.</EmptyState>
        : <ul className="max-w-3xl divide-y divide-line overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface">{items.map((n) => <Row key={n.id} item={n} />)}</ul>}
    </div>
  );
}
