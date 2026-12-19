import { useEffect, useRef, type ReactNode } from "react";
import { Play, X } from "lucide-react";
import { create } from "zustand";
import type { Album } from "@/api/types";
import { artistOf } from "@/api/db";
import { api as request } from "@/api/client";
import { useApp } from "@/store/app";
import { cn } from "@/lib/cn";

const usePlayer = create<{ album: Album | null }>(() => ({ album: null }));

interface Controller { play(): void; destroy(): void; addListener(event: "ready", cb: () => void): void }
interface IFrameApi {
  createController(el: HTMLElement, options: { uri: string; width: string; height: number }, cb: (c: Controller) => void): void;
}
declare global {
  interface Window { onSpotifyIframeApiReady?: (api: IFrameApi) => void }
}

let api: Promise<IFrameApi> | null = null;
function loadApi() {
  api ??= new Promise<IFrameApi>((resolve, reject) => {
    window.onSpotifyIframeApiReady = resolve;
    const script = document.createElement("script");
    script.src = "https://open.spotify.com/embed/iframe-api/v1";
    script.onerror = () => { api = null; script.remove(); reject(new Error("Spotify iframe API unavailable")); };
    document.body.append(script);
  });
  return api;
}

/** Шукає альбом у Spotify, коли його вперше хочуть послухати. */
export async function resolveSpotify(albumId: string) {
  try {
    const { spotifyId } = await request<{ spotifyId: string | null }>(`/albums/${albumId}/spotify`, "POST");
    if (spotifyId) void useApp.getState().reload();
    return spotifyId;
  } catch {
    return null; // гість або Spotify не підключений
  }
}

async function play(album: Album) {
  usePlayer.setState({ album });
  if (album.spotifyId) return;
  const spotifyId = await resolveSpotify(album.id);
  if (spotifyId && usePlayer.getState().album === album) usePlayer.setState({ album: { ...album, spotifyId } });
}

/** Обкладинка з кнопкою play, що з'являється при наведенні (на телефоні видима завжди). */
export function Playable({ album, size = "md", className, children }: { album: Album; size?: "sm" | "md"; className?: string; children: ReactNode }) {
  return (
    <div className={cn("group relative min-w-0", className)}>
      {children}
      <div className="pointer-events-none absolute inset-x-0 top-0 flex aspect-square items-center justify-center">
        <button
          type="button"
          onClick={() => play(album)}
          aria-label={`Слухати ${album.title}`}
          title="Слухати"
          className={cn(
            "pressable pointer-events-auto flex items-center justify-center rounded-full bg-accent text-ground shadow-lg",
            "opacity-0 transition-opacity duration-150 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100",
            size === "sm" ? "h-8 w-8" : "h-12 w-12",
          )}
        >
          <Play size={size === "sm" ? 14 : 20} fill="currentColor" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

/** Міні-плеєр Spotify: лишається на місці під час переходів між сторінками. */
export function Player() {
  const album = usePlayer((s) => s.album);
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const box = host.current;
    if (!album?.spotifyId || !box) return;
    const uri = `spotify:album:${album.spotifyId}`;
    const slot = document.createElement("div");
    box.replaceChildren(slot);
    let controller: Controller | undefined;
    let cancelled = false;
    loadApi().then(
      (spotify) => {
        if (cancelled) return;
        spotify.createController(slot, { uri, width: "100%", height: 152 }, (c) => {
          if (cancelled) return c.destroy();
          controller = c;
          c.addListener("ready", () => c.play());
        });
      },
      () => {
        if (cancelled) return;
        const frame = document.createElement("iframe");
        frame.src = `https://open.spotify.com/embed/album/${album.spotifyId}`;
        frame.allow = "autoplay; encrypted-media";
        frame.className = "h-[152px] w-full border-0";
        box.replaceChildren(frame);
      },
    );
    return () => {
      cancelled = true;
      controller?.destroy();
      box.replaceChildren();
    };
  }, [album]);

  if (!album) return null;
  return (
    <section aria-label={`Плеєр: ${album.title}`} className="fixed inset-x-2 bottom-[4.5rem] z-50 rounded-[var(--radius-lg)] border border-line bg-surface p-2 shadow-2xl md:inset-x-auto md:bottom-4 md:right-4 md:w-[380px]">
      <div className="mb-1 flex items-center justify-between gap-2 pl-1">
        <p className="truncate text-sm font-medium">{album.title} <span className="font-normal text-ink-2">· {artistOf(album).name}{album.tags[0] && ` · ${album.tags[0].tag}`}</span></p>
        <button type="button" onClick={() => usePlayer.setState({ album: null })} aria-label="Закрити плеєр" className="pressable flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-ink-2 hover:bg-raised hover:text-ink">
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      <div ref={host} className={cn("overflow-hidden rounded-xl", album.spotifyId ? "h-[152px]" : "hidden")} />
      {!album.spotifyId && (
        <a className="block px-1 pb-1 text-sm text-accent hover:underline" target="_blank" rel="noreferrer"
          href={`https://open.spotify.com/search/${encodeURIComponent(`${artistOf(album).name} ${album.title}`)}`}>
          Відкрити в Spotify
        </a>
      )}
    </section>
  );
}
