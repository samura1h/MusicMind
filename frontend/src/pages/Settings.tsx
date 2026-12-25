import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";
import { api, ApiError } from "@/api/client";
import { useDb } from "@/api/db";
import type { Integration } from "@/api/types";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { HistoryUpload } from "@/components/HistoryUpload";
import { Button, EmptyState, Input, Label, Textarea, TextLink, useToast } from "@/components/ui";
import { date } from "@/lib/format";

interface Job { id: string; status: "queued" | "running" | "done" | "failed"; total: number; done: number; error: string | null }

function Card({ title, children, desc }: { title: string; desc?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-[var(--radius-lg)] border border-line bg-surface p-5 md:p-6">
      <h2 className="text-lg font-semibold">{title}</h2>
      {desc && <p className="mt-1 max-w-[62ch] text-sm text-ink-2">{desc}</p>}
      <div className="mt-5">{children}</div>
    </section>
  );
}

const Note = ({ children }: { children: React.ReactNode }) => (
  <div className="rounded-[var(--radius-md)] border border-line bg-raised px-4 py-3 text-sm text-ink-2">{children}</div>
);

/** Опитує /import-jobs/{id} кожні 2 с, доки імпорт не завершиться. */
function Progress({ jobId, onFinish }: { jobId: string; onFinish: () => void }) {
  const [job, setJob] = useState<Job | null>(null);
  const reload = useApp((s) => s.reload);
  const toast = useToast();

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let active = true;
    const poll = async () => {
      try {
        const next = await api<Job>(`/import-jobs/${jobId}`);
        if (!active) return;
        setJob(next);
        if (next.status === "done" || next.status === "failed") {
          await reload();
          toast(next.status === "done" ? "Імпорт завершено, профіль смаку перераховано" : next.error ?? "Імпорт не вдався");
          onFinish();
          return;
        }
      } catch (e) {
        if (!active) return;
        toast((e as Error).message);
        if (e instanceof ApiError && e.status < 500) return onFinish(); // такого завдання немає: далі питати марно
      }
      if (active) timer = setTimeout(poll, 2000);
    };
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [jobId, onFinish, reload, toast]);

  const percent = job?.total ? Math.round((100 * job.done) / job.total) : 0;
  return (
    <div className="mb-6 rounded-[var(--radius-lg)] border border-line bg-surface p-5" role="status" aria-live="polite">
      <div className="mb-1.5 flex justify-between text-sm">
        <span className="text-ink-2">{job?.status === "running" ? "Зіставляємо альбоми…" : "Імпорт у черзі…"}</span>
        <span className="num">{percent}%</span>
      </div>
      <div className="h-2 rounded-full bg-raised"><div className="h-full rounded-full bg-accent transition-[width] duration-200 ease-out" style={{ width: `${percent}%` }} /></div>
    </div>
  );
}

function Connected({ info, onImport, onDisconnect, busy }: { info: Integration; onImport: () => void; onDisconnect: () => void; busy: boolean }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="flex items-center gap-2 text-ink-2">
        <CheckCircle2 size={18} className="text-success" aria-hidden="true" />
        Підключено як <span className="font-medium text-ink">{info.username}</span>
        {info.lastSync && <span className="text-ink-3">· оновлено {date(info.lastSync)}</span>}
      </p>
      <div className="flex gap-2">
        <Button size="sm" onClick={onImport} disabled={busy}>Оновити зараз</Button>
        <Button size="sm" variant="ghost" onClick={onDisconnect} disabled={busy}>Відключити</Button>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const db = useDb();
  const toast = useToast();
  const { run, signOut } = useApp();
  const [params, setParams] = useSearchParams();
  const [jobId, setJobId] = useState(params.get("job") ?? "");
  const [nick, setNick] = useState("");
  const { lastfm, spotify } = db.integrations;
  const [finish] = useState(() => () => setJobId(""));

  // Повернення з авторизації Spotify
  const status = params.get("spotify");
  useEffect(() => {
    if (!status) return;
    toast(status === "connected" ? "Spotify підключено, починаємо імпорт" : params.get("reason") ?? "Не вдалося підключити Spotify");
    setParams({}, { replace: true });
  }, [status, params, setParams, toast]);

  if (!db.signedIn) {
    return <EmptyState title="Увійдіть, щоб змінити налаштування" action={<TextLink to="/login">Увійти</TextLink>} />;
  }

  const start = (path: string, body?: unknown) => run(async () => setJobId((await api<Job>(path, "POST", body)).id));
  const disconnect = async (provider: string) => {
    if (await run(() => api(`/integrations/${provider}`, "DELETE"))) toast("Відключено, імпортовану історію прибрано");
  };
  const connectSpotify = async () => {
    try {
      window.location.assign((await api<{ url: string }>("/integrations/spotify/authorize")).url);
    } catch (e) {
      toast((e as Error).message);
    }
  };
  const saveProfile = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = { display_name: f.get("dn"), username: f.get("un"), bio: f.get("bio") };
    if (await run(() => api("/users/me", "PATCH", body))) toast("Профіль збережено");
  };

  return (
    <div>
      <PageHeader title="Налаштування" />
        {jobId && <Progress jobId={jobId} onFinish={finish} />}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <div className="space-y-6">
        <Card title="Spotify" desc="Імпортуємо недавно прослухане й улюблені треки. Вони враховуються у профілі смаку разом з вашими оцінками.">
          {spotify.connected ? (
            <Connected info={spotify} busy={jobId !== ""} onImport={() => start("/integrations/spotify/import")} onDisconnect={() => disconnect("spotify")} />
          ) : spotify.enabled ? (
            <Button variant="primary" onClick={connectSpotify}>Підключити Spotify</Button>
          ) : (
            <Note>Spotify ще не налаштовано на сервері: додайте SPOTIFY_CLIENT_ID у файл .env і перезапустіть бекенд.</Note>
          )}
        </Card>

        <Card title="Повна історія Spotify" desc="Сайту Spotify віддає лише останні 50 треків. Давніші прослуховування є у файлах, які Spotify надсилає вам на запит.">
          <HistoryUpload />
        </Card>

        </div>
        <div className="space-y-6">
        <Card title="Профіль">
          <form className="grid gap-4" onSubmit={saveProfile}>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div><Label htmlFor="dn">Ім'я</Label><Input id="dn" name="dn" defaultValue={db.me.displayName} maxLength={80} required /></div>
              <div><Label htmlFor="un" hint="латиниця, цифри, _">Нікнейм</Label><Input id="un" name="un" defaultValue={db.me.username} pattern="[a-z0-9_]{3,32}" required /></div>
            </div>
            <div><Label htmlFor="bio" hint="до 300 символів">Про себе</Label><Textarea id="bio" name="bio" defaultValue={db.me.bio} maxLength={300} className="min-h-24" /></div>
            <div className="flex gap-2">
              <Button variant="primary" type="submit">Зберегти</Button>
              <Button type="button" variant="ghost" onClick={async () => { await signOut(); window.location.assign("/"); }}>Вийти</Button>
            </div>
          </form>
        </Card>

        <Card title="Last.fm" desc="Імпортуємо історію прослуховувань за останні 12 місяців.">
          {lastfm.connected ? (
            <Connected info={lastfm} busy={jobId !== ""} onImport={() => start("/integrations/lastfm/import")} onDisconnect={() => disconnect("lastfm")} />
          ) : lastfm.enabled ? (
            <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (nick.trim()) start("/integrations/lastfm", { username: nick.trim() }); }}>
              <div className="min-w-56 flex-1"><Label htmlFor="lfm">Нікнейм на Last.fm</Label><Input id="lfm" value={nick} onChange={(e) => setNick(e.target.value)} /></div>
              <Button variant="primary" type="submit" disabled={!nick.trim() || jobId !== ""}>Імпортувати</Button>
            </form>
          ) : (
            <Note>Last.fm ще не налаштовано на сервері: додайте LASTFM_API_KEY у файл .env і перезапустіть бекенд.</Note>
          )}
        </Card>
        </div>
      </div>
    </div>
  );
}
