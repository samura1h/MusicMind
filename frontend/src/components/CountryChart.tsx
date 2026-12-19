import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useApp } from "@/store/app";
import { Button, Segmented, Select, Skeleton, useToast } from "@/components/ui";

interface Item { id: string; title: string; artist: string; coverUrl: string; url?: string; genre: string | null }

const CODES = ["ua", "us", "gb", "pl", "de", "fr", "es", "it", "nl", "se", "cz", "tr", "ca", "br", "mx", "jp", "kr", "au"];
const names = new Intl.DisplayNames(["uk"], { type: "region" });
const countries = CODES.map((c) => ({ value: c, label: names.of(c.toUpperCase())! })).sort((a, b) => a.label.localeCompare(b.label, "uk"));

/** Країна користувача: збережений вибір, часовий пояс або регіон мови браузера. */
function myCountry() {
  const saved = localStorage.getItem("musicmind-country");
  if (saved) return saved;
  if (/Kyiv|Kiev/.test(Intl.DateTimeFormat().resolvedOptions().timeZone)) return "ua";
  const region = navigator.languages.map((l) => l.split("-")[1]?.toLowerCase()).find((r) => r && CODES.includes(r));
  return region ?? "ua";
}

export function CountryChart() {
  const [country, setCountry] = useState(myCountry);
  const [kind, setKind] = useState<"albums" | "songs">("albums");
  const [state, setState] = useState<{ key: string; items: Item[]; error: string }>({ key: "", items: [], error: "" });
  const [busy, setBusy] = useState("");
  const run = useApp((s) => s.run);
  const navigate = useNavigate();
  const toast = useToast();
  const key = `${country}/${kind}`;

  useEffect(() => {
    let active = true;
    api<Item[]>(`/charts/country?country=${country}&kind=${kind}`)
      .then((items) => active && setState({ key, items, error: "" }))
      .catch((e: Error) => active && setState({ key, items: [], error: e.message }));
    return () => { active = false; };
  }, [country, kind, key]);

  const open = async (id: string) => {
    setBusy(id);
    let albumId = "";
    const ok = await run(async () => {
      albumId = (await api<{ id: string }>("/catalog/import", "POST", { source: "apple", id, country })).id;
    });
    setBusy("");
    if (ok) navigate(`/album/${albumId}`);
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select id="country" label="Країна" value={country} options={countries}
          onChange={(v) => { localStorage.setItem("musicmind-country", v); setCountry(v); }} />
        <Segmented label="Що показати" value={kind} onChange={setKind} options={[{ value: "albums", label: "Альбоми" }, { value: "songs", label: "Пісні" }]} />
      </div>
      <p className="mb-4 text-sm text-ink-3">Найпопулярніше зараз за даними Apple Music.</p>

      {state.key !== key ? (
        <div className="space-y-3" aria-label="Завантажуємо">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-16" />)}</div>
      ) : state.error ? (
        <p className="text-warning" role="alert">{state.error}</p>
      ) : (
        <ol className="divide-y divide-line">
          {state.items.map((x, i) => (
            <li key={x.id} className="flex items-center gap-4 py-3">
              <span className="num w-7 shrink-0 text-right text-lg font-semibold text-ink-3">{i + 1}</span>
              <img src={x.coverUrl} alt="" loading="lazy" className="h-14 w-14 shrink-0 rounded-[var(--radius-xs)] object-cover" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{x.title}</p>
                <p className="truncate text-sm text-ink-2">{x.artist}{x.genre && <span className="text-ink-3"> · {x.genre}</span>}</p>
              </div>
              {kind === "albums" && (
                <Button size="sm" disabled={busy !== ""} onClick={() => open(x.id).catch((e: Error) => toast(e.message))}>
                  {busy === x.id ? "Відкриваємо…" : "Відкрити"}
                </Button>
              )}
              <a className="pressable inline-flex h-8 shrink-0 items-center rounded-[var(--radius-sm)] border border-line bg-raised px-3 text-sm font-medium text-ink hover:border-accent hover:bg-accent hover:text-accent-ink" target="_blank" rel="noreferrer"
                href={`https://open.spotify.com/search/${encodeURIComponent(`${x.artist} ${x.title}`)}`}>Spotify</a>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
