import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import { albumsById, useDb, usersById } from "@/api/db";
import type { Report } from "@/api/types";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { Button, EmptyState, useToast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { count, date, num } from "@/lib/format";

const statusLabel = { open: "Відкрита", resolved: "Прийнято", rejected: "Відхилено" } as const;
const statusClass = { open: "text-warning bg-warning/12 border-warning/30", resolved: "text-success bg-success/12 border-success/30", rejected: "text-ink-3 bg-raised border-line" } as const;

interface Health { provider: string; enabled: boolean; requests: number; p50: number | null; cache: number | null; errors: number | null }
const names: Record<string, string> = { musicbrainz: "MusicBrainz", lastfm: "Last.fm", spotify: "Spotify" };

export default function AdminPage() {
  const db = useDb();
  const run = useApp((s) => s.run);
  const moderator = db.me.role !== "user";
  const [apiHealth, setHealth] = useState<Health[]>([]);
  useEffect(() => {
    if (moderator) api<Health[]>("/admin/api-health").then(setHealth, () => setHealth([]));
  }, [moderator]);
  const toast = useToast();
  const open = db.reports.filter((r) => r.status === "open").length;
  if (!moderator) return <EmptyState title="Цей розділ лише для модераторів" />;

  const decide = async ({ id, reviewId, replyId }: Report, status: "resolved" | "rejected") => {
    const ok = await run(async () => {
      if (status === "resolved") await api(replyId ? `/admin/replies/${replyId}/hide` : `/admin/reviews/${reviewId}/hide`, "PATCH", { value: true });
      await api(`/admin/reports/${id}`, "PATCH", { status });
    });
    if (ok) toast(status === "resolved" ? (replyId ? "Відповідь приховано" : "Рецензію приховано") : "Скаргу відхилено");
  };
  const block = async (id: string, value: boolean) => {
    if (await run(() => api(`/admin/users/${id}/block`, "PATCH", { value }))) toast(value ? "Користувача заблоковано" : "Користувача розблоковано");
  };

  return (
    <div>
      <PageHeader title="Модерація">
        {open ? `${count(open, ["скарга чекає", "скарги чекають", "скарг чекають"])} рішення.` : "Відкритих скарг немає."}
      </PageHeader>

      <dl className="mb-10 grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-lg)] border border-line bg-line sm:grid-cols-4">
        {[
          ["Користувачі", db.users.length], ["Альбоми в каталозі", db.albums.length],
          ["Оцінки", db.ratings.length], ["Рецензії", db.reviews.length],
        ].map(([k, v]) => (
          <div key={k} className="bg-surface p-4">
            <dt className="text-sm text-ink-2">{k}</dt>
            <dd className="num mt-1 text-2xl font-semibold">{num(v as number)}</dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="reports">
        <h2 id="reports" className="mb-4 text-xl font-semibold">Скарги на рецензії та відповіді</h2>
        <div className="overflow-x-auto rounded-[var(--radius-lg)] border border-line">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="bg-surface text-ink-2">
              <tr><th className="px-4 py-3 font-medium">Текст</th><th className="px-4 py-3 font-medium">Причина</th><th className="px-4 py-3 font-medium">Дата</th><th className="px-4 py-3 font-medium">Статус</th><th className="px-4 py-3"><span className="sr-only">Дії</span></th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {db.reports.map((r) => {
                const album = albumsById.get(r.albumId);
                return (
                  <tr key={r.id} className="align-top">
                    <td className="px-4 py-3">
                      {album && <Link to={`/album/${album.id}`} className="font-medium hover:text-accent">{album.title}</Link>}
                      <p className="text-ink-3">{r.replyId ? "відповідь" : "рецензія"} від {usersById.get(r.authorId)?.displayName}</p>
                      <p className="mt-1 line-clamp-2 max-w-[40ch] text-ink-2">{r.body}</p>
                    </td>
                    <td className="px-4 py-3 text-ink-2">{r.reason}<p className="text-ink-3">скаржник: {usersById.get(r.reporterId)?.displayName}</p></td>
                    <td className="px-4 py-3 text-ink-2 whitespace-nowrap">{date(r.date)}</td>
                    <td className="px-4 py-3"><span className={cn("inline-flex h-6 items-center rounded-full border px-2.5 text-xs font-medium", statusClass[r.status])}>{statusLabel[r.status]}</span></td>
                    <td className="px-4 py-3">
                      {r.status === "open" && (
                        <div className="flex justify-end gap-2">
                          <Button size="sm" variant="danger" onClick={() => decide(r, "resolved")}>{r.replyId ? "Приховати відповідь" : "Приховати рецензію"}</Button>
                          <Button size="sm" variant="ghost" onClick={() => decide(r, "rejected")}>Відхилити</Button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="users" className="mt-12">
        <h2 id="users" className="mb-4 text-xl font-semibold">Користувачі</h2>
        <ul className="divide-y divide-line rounded-[var(--radius-lg)] border border-line">
          {db.users.map((u) => (
            <li key={u.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
              <span><Link to={`/u/${u.username}`} className="font-medium hover:text-accent">{u.displayName}</Link> <span className="text-ink-3">@{u.username}{u.blocked ? " · заблоковано" : ""}</span></span>
              {u.id !== db.me.id && u.role === "user" && (
                <Button size="sm" variant={u.blocked ? "secondary" : "danger"} onClick={() => block(u.id, !u.blocked)}>{u.blocked ? "Розблокувати" : "Заблокувати"}</Button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="api" className="mt-12">
        <h2 id="api" className="mb-1 text-xl font-semibold">Зовнішні API за добу</h2>
        <p className="mb-4 text-sm text-ink-3">За останні 24 години, з журналу запитів api_request_log.</p>
        <div className="overflow-x-auto rounded-[var(--radius-lg)] border border-line">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="bg-surface text-ink-2"><tr><th className="px-4 py-3 font-medium">Сервіс</th><th className="px-4 py-3 text-right font-medium">Медіана, мс</th><th className="px-4 py-3 text-right font-medium">З кешу</th><th className="px-4 py-3 text-right font-medium">Помилки</th><th className="px-4 py-3 font-medium">Примітка</th></tr></thead>
            <tbody className="divide-y divide-line">
              {apiHealth.map((a) => (
                <tr key={a.provider}>
                  <td className="px-4 py-3 font-medium">{names[a.provider]}</td>
                  <td className="num px-4 py-3 text-right">{a.p50 ?? "—"}</td>
                  <td className="num px-4 py-3 text-right">{a.cache === null ? "—" : `${Math.round(a.cache * 100)}%`}</td>
                  <td className={cn("num px-4 py-3 text-right", (a.errors ?? 0) > 0.01 && "text-warning")}>{a.errors === null ? "—" : `${(a.errors * 100).toFixed(1).replace(".", ",")}%`}</td>
                  <td className="px-4 py-3 text-ink-2">{a.enabled ? `запитів: ${a.requests}` : "вимкнено"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
