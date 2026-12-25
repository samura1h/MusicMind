import { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { api } from "@/api/client";
import { useApp } from "@/store/app";
import { count, num } from "@/lib/format";
import { parseHistory, type HistoryPlay } from "@/lib/spotifyHistory";
import { Button, useToast } from "./ui";

const PART = 2000;

/** Завантаження історії з файлів Spotify: через API доступні лише останні 50 треків. */
export function HistoryUpload({ onDone }: { onDone?: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [percent, setPercent] = useState<number | null>(null);
  const reload = useApp((s) => s.reload);
  const toast = useToast();

  const upload = async (files: File[]) => {
    setPercent(0);
    let added = 0;
    try {
      const plays: HistoryPlay[] = [];
      for (const file of files) {
        try {
          plays.push(...parseHistory(JSON.parse(await file.text())));
        } catch {
          throw new Error(`Не вдалося прочитати ${file.name}. Розпакуйте архів і виберіть файли .json`);
        }
      }
      if (!plays.length) throw new Error("У цих файлах немає прослуховувань. Потрібні файли, назва яких починається зі «Streaming»");
      for (let i = 0; i < plays.length; i += PART) {
        const part = { plays: plays.slice(i, i + PART), last: i + PART >= plays.length };
        added += (await api<{ added: number }>("/integrations/spotify/history", "POST", part)).added;
        setPercent(Math.round((100 * Math.min(i + PART, plays.length)) / plays.length));
      }
      toast(added ? `Додано ${count(added, ["прослуховування", "прослуховування", "прослуховувань"])}` : "Усі ці прослуховування вже були в історії");
    } catch (e) {
      toast((e as Error).message + (added ? `. Збережено ${num(added)}, можна завантажити файли ще раз` : ""));
    } finally {
      if (added) {
        await reload();
        onDone?.();
      }
      setPercent(null);
      if (input.current) input.current.value = "";
    }
  };

  return (
    <div className="text-sm text-ink-2">
      <ol className="list-decimal space-y-1 pl-5">
        <li>Відкрийте <a className="text-ink underline hover:text-accent" href="https://www.spotify.com/account/privacy/" target="_blank" rel="noreferrer">сторінку приватності Spotify</a> і замовте «Account data» (останній рік) або «Extended streaming history» (весь час).</li>
        <li>Коли Spotify надішле лист, завантажте архів і розпакуйте його.</li>
        <li>Виберіть тут файли, назва яких починається зі «Streaming».</li>
      </ol>
      <input ref={input} type="file" accept=".json,application/json" multiple className="sr-only" tabIndex={-1} aria-label="Файли історії Spotify"
        onChange={(e) => { const files = [...(e.target.files ?? [])]; if (files.length) void upload(files); }} />
      <Button size="sm" className="mt-4" disabled={percent !== null} onClick={() => input.current?.click()}>
        <Upload size={16} aria-hidden="true" /> {percent === null ? "Завантажити історію" : `Завантажуємо… ${percent}%`}
      </Button>
    </div>
  );
}
