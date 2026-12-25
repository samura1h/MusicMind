import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import { albumsById, useDb, usersById } from "@/api/db";
import { useApp } from "@/store/app";
import { Cover } from "./Cover";
import { Playable } from "./Player";
import { Avatar, Button, useToast } from "./ui";

interface Play {
  userId: string; track: string; artist: string; playedAt: string;
  albumId: string | null; album: string | null; coverUrl: string | null;
}

function ago(iso: string) {
  const minutes = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 10) return "щойно";
  if (minutes < 60) return `${minutes} хв тому`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} год тому`;
  return `${Math.floor(minutes / 1440)} дн тому`;
}

/** Як «Активність друзів» у Spotify: останній трек друзів, які підключили свій Spotify. */
export function FriendsActivity() {
  const db = useDb();
  const toggleFollow = useApp((s) => s.toggleFollow);
  const toast = useToast();
  const [plays, setPlays] = useState<Play[]>([]);
  const following = db.following.join();

  useEffect(() => {
    if (!db.signedIn || !following) return setPlays([]);
    let active = true;
    const load = () => api<Play[]>("/activity/friends").then((r) => { if (active) setPlays(r); }, () => {});
    void load();
    const timer = setInterval(load, 60_000);
    return () => { active = false; clearInterval(timer); };
  }, [db.signedIn, following]);

  const people = db.users.filter((u) => u.spotify && !u.blocked);
  const hasFriends = people.some((u) => db.following.includes(u.id));

  const invite = async () => {
    const link = `${window.location.origin}/register`;
    try {
      await navigator.clipboard.writeText(link);
    } catch {
      return toast(`Надішліть другу посилання: ${link}`);
    }
    const local = ["127.0.0.1", "localhost"].includes(window.location.hostname);
    toast(local ? "Посилання скопійовано, але воно відкриється лише на цьому комп'ютері" : "Посилання для друга скопійовано");
  };

  const suggestions = people.filter((u) => u.id !== db.me.id && !db.following.includes(u.id)).slice(0, 5);

  return (
    <div className="space-y-6">
      {plays.length > 0 ? (
        <ul className="divide-y divide-line rounded-[var(--radius-md)] border border-line bg-surface">
          {plays.map((p) => {
            const user = usersById.get(p.userId);
            if (!user) return null;
            const album = p.albumId ? albumsById.get(p.albumId) : undefined;
            return (
              <li key={p.userId} className="flex items-center gap-3 p-3">
                <Avatar user={user} size={32} />
                <div className="min-w-0 flex-1 text-sm">
                  <p className="flex justify-between gap-2">
                    <Link to={`/u/${user.username}`} className="truncate font-medium hover:underline">{user.displayName}</Link>
                    <span className="shrink-0 text-xs text-ink-3">{ago(p.playedAt)}</span>
                  </p>
                  <p className="truncate">{p.track}</p>
                  <p className="truncate text-ink-3">
                    {p.artist}{album && <> · <Link to={`/album/${album.id}`} className="hover:text-accent">{album.title}</Link></>}
                  </p>
                </div>
                {album && <Playable album={album} size="sm" className="w-12 shrink-0"><Cover album={album} /></Playable>}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-sm text-ink-2">
          {hasFriends ? "Друзі ще нічого не слухали у Spotify."
            : suggestions.length ? "Додайте друзів, і тут буде видно, що вони слухають."
            : "Запросіть друзів увійти через Spotify, і тут буде видно, що вони слухають."}
        </p>
      )}

      {suggestions.length > 0 && (
        <div>
          <h3 className="mb-2 font-semibold">Кого додати</h3>
          <ul className="space-y-2">
            {suggestions.map((u) => (
              <li key={u.id} className="flex items-center gap-3">
                <Avatar user={u} size={28} />
                <Link to={`/u/${u.username}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:underline">{u.displayName}</Link>
                <Button size="sm" onClick={() => void toggleFollow(u.username)} aria-label={`Стежити за ${u.displayName}`}>Стежити</Button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {db.signedIn && <Button size="sm" onClick={() => void invite()}>Запросити друга</Button>}
    </div>
  );
}
