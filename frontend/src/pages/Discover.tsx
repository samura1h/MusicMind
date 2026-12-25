import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Compass } from "lucide-react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { cn } from "@/lib/cn";
import { Button, EmptyState, Skeleton, TextLink } from "@/components/ui";

interface Card { id: string; title: string; artist: string; coverUrl: string | null }
type Library = Record<"saved" | "top" | "recent", Card[]>;

const sections = [
  ["top", "Ви зараз слухаєте найчастіше"],
  ["recent", "Нещодавно прослухане"],
  ["saved", "Збережені альбоми"],
] as const;

export default function DiscoverPage() {
  const db = useDb();
  const run = useApp((s) => s.run);
  const navigate = useNavigate();
  const connected = db.signedIn && db.integrations.spotify.connected;
  const [library, setLibrary] = useState<Library | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (connected) api<Library>("/integrations/spotify/library").then(setLibrary, (e: Error) => setError(e.message));
  }, [connected]);

  const genreOf = (name: string) => db.artists.find((x) => x.name.toLowerCase() === name.toLowerCase())?.tags[0]?.tag;

  const open = async (id: string) => {
    let albumId = "";
    if (await run(async () => { albumId = (await api<{ id: string }>("/catalog/import", "POST", { source: "spotify", id })).id; })) {
      navigate(`/album/${albumId}`);
    }
  };

  return (
    <div>
      <PageHeader title="Для вас">Музика з вашого Spotify. Рекомендації MusicMind — у розділі <TextLink to="/me/taste">Мій смак</TextLink>.</PageHeader>
      {!connected ? (
        <EmptyState icon={<Compass size={22} />} title="Підключіть Spotify"
          action={<Button size="sm" variant="primary" onClick={() => navigate(db.signedIn ? "/settings" : "/login")}>{db.signedIn ? "Перейти до налаштувань" : "Увійти"}</Button>}>
          Тут з'являться ваші альбоми: улюблене, нещодавно прослухане й збережене.
        </EmptyState>
      ) : error ? (
        <p className="text-warning" role="alert">{error}. Якщо Spotify підключено давно, відключіть і підключіть його ще раз.</p>
      ) : !library ? (
        <Skeleton className="h-40" />
      ) : (
        sections.map(([key, title]) => library[key].length > 0 && (
          <section key={key} aria-label={title} className="mb-12">
            <h2 className="mb-4 text-xl font-semibold">{title}</h2>
            <ul className="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-4 lg:grid-cols-6">
              {library[key].map((a, i) => (
                <li key={a.id} className={cn("min-w-0", key === "top" && i === 0 && "col-span-2 sm:row-span-2")}>
                  <button onClick={() => open(a.id)} className="pressable group block w-full text-left">
                    {a.coverUrl && <img src={a.coverUrl} alt="" loading="lazy" className="aspect-square w-full rounded-[var(--radius-xs)] object-cover shadow-[0_8px_24px_-12px_rgb(0_0_0/0.8)]" />}
                    <span className="mt-2 block truncate font-medium group-hover:text-accent">{a.title}</span>
                    <span className="block truncate text-sm text-ink-2">{a.artist}</span>
                    <span className="block truncate text-xs text-ink-3">{genreOf(a.artist)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </div>
  );
}
