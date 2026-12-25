import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Flag, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import { useDb, usersById } from "@/api/db";
import type { Reply, Review } from "@/api/types";
import { useApp } from "@/store/app";
import { date } from "@/lib/format";
import { Avatar, Button, Skeleton, Textarea, useToast } from "./ui";

const action = "pressable inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] px-2 text-ink-3 hover:bg-raised hover:text-ink-2";

/** Відповіді до рецензії: завантажуються, коли їх розгорнули. */
export function Replies({ review, onChange }: { review: Review; onChange?: () => void }) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const [rows, setRows] = useState<Reply[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api<Reply[]>(`/reviews/${review.id}/replies`).then(
    (r) => { setRows(r); setFailed(false); }, () => setFailed(true)), [review.id]);
  useEffect(() => void load(), [load]);

  const act = async (request: () => Promise<unknown>, done: string) => {
    setBusy(true);
    const ok = await run(request);
    setBusy(false);
    if (!ok) return false;
    toast(done);
    await load();
    onChange?.();
    return true;
  };
  const send = async () => {
    if (await act(() => api(`/reviews/${review.id}/replies`, "POST", { body: draft.trim() }), "Відповідь опубліковано")) setDraft("");
  };

  return (
    <section aria-label="Відповіді" className="mt-3 border-t border-line pt-4">
      {failed && <p className="mb-3 text-sm text-warning" role="alert">Не вдалося завантажити відповіді. Закрийте їх і відкрийте ще раз.</p>}
      {!rows && !failed && <Skeleton className="h-10" />}
      {rows && rows.length > 0 && (
        <ul className="mb-4 space-y-4">
          {rows.map((r) => {
            const user = usersById.get(r.userId);
            if (!user) return null;
            return (
              <li key={r.id} className="flex gap-3">
                <Avatar user={user} size={28} />
                <div className="min-w-0 flex-1 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-x-2">
                    <p><Link to={`/u/${user.username}`} className="font-medium hover:underline">{user.displayName}</Link>
                      <span className="text-ink-3"> · {date(r.date)}{r.hidden && " · приховано"}</span></p>
                    {r.userId === db.me.id ? (
                      <button type="button" className={action} disabled={busy} aria-label="Видалити відповідь"
                        onClick={() => { if (window.confirm("Видалити вашу відповідь?")) void act(() => api(`/replies/${r.id}`, "DELETE"), "Відповідь видалено"); }}><Trash2 size={15} /></button>
                    ) : (
                      <button type="button" className={action} disabled={busy} aria-label="Поскаржитися на відповідь"
                        onClick={() => {
                          const reason = window.prompt("Чому ви скаржитесь на цю відповідь?")?.trim();
                          if (reason && reason.length >= 3) void act(() => api(`/replies/${r.id}/report`, "POST", { reason: reason.slice(0, 300) }), "Скаргу надіслано модераторам");
                        }}><Flag size={15} /></button>
                    )}
                  </div>
                  <p className="mt-0.5 max-w-[68ch] whitespace-pre-line break-words text-ink-2">{r.body}</p>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {db.signedIn ? (
        <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <label htmlFor={`reply-${review.id}`} className="sr-only">Ваша відповідь</label>
          <Textarea id={`reply-${review.id}`} value={draft} maxLength={2000} onChange={(e) => setDraft(e.target.value)} className="min-h-20" placeholder="Погоджуєтесь? Почули інакше?" />
          <Button size="sm" type="submit" className="mt-2" disabled={busy || !draft.trim()}>Відповісти</Button>
        </form>
      ) : <p className="text-sm text-ink-2"><Link to="/login" className="underline hover:text-ink">Увійдіть</Link>, щоб відповісти.</p>}
    </section>
  );
}
