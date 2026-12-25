import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { Backdrop } from "@/components/Backdrop";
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

  const actions = (x: Item) => (
    <>
              {kind === "albums" && (
                <Button size="sm" disabled={busy !== ""} onClick={() => open(x.id).catch((e: Error) => toast(e.message))}>
                  {busy === x.id ? "Відкриваємо…" : "Оцінити"}
                </Button>
              )}
              <a className="pressable inline-flex h-8 shrink-0 items-center rounded-[var(--radius-sm)] border border-line bg-raised px-3 text-sm font-medium text-ink hover:border-accent hover:bg-accent hover:text-accent-ink" target="_blank" rel="noreferrer"
                href={`https://open.spotify.com/search/${encodeURIComponent(`${x.artist} ${x.title}`)}`}>Spotify</a>
    </>
  );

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
        <>
        <ol className="-mx-4 mb-8 flex snap-x scroll-px-4 gap-4 overflow-x-auto px-4 sm:mx-0 sm:grid sm:grid-cols-3 sm:overflow-visible sm:px-0" aria-label="Перша трійка">
          {state.items.slice(0, 3).map((x, i) => (
            <li key={x.id} className="relative isolate w-[72%] min-w-0 shrink-0 snap-start rounded-[var(--radius-lg)] border border-line bg-surface p-5 sm:w-auto">
              <Backdrop album={{ coverUrl: x.coverUrl, palette: ["#24201e"] }} />
              <p className="num mb-3 text-3xl font-bold">{i + 1}</p>
              <img src={x.coverUrl} alt="" className="aspect-square w-full rounded-[var(--radius-xs)] object-cover shadow-[0_8px_24px_-12px_rgb(0_0_0/0.8)]" />
              <p className="mt-3 truncate text-[17px] font-semibold">{x.title}</p>
              <p className="truncate text-sm text-ink-2">{x.artist}{x.genre && ` · ${x.genre}`}</p>
              <div className="mt-4 flex gap-2">{actions(x)}</div>
            </li>
          ))}
        </ol>
        <ol start={4} className="divide-y divide-line">
          {state.items.slice(3).map((x, i) => (
            <li key={x.id} className="flex items-center gap-4 py-3">
              <span className="num w-7 shrink-0 text-right text-lg font-semibold text-ink-3">{i + 4}</span>
              <img src={x.coverUrl} alt="" loading="lazy" className="h-16 w-16 shrink-0 rounded-[var(--radius-xs)] object-cover" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{x.title}</p>
                <p className="truncate text-sm text-ink-2">{x.artist}{x.genre && <span className="text-ink-3"> · {x.genre}</span>}</p>
              </div>
              {actions(x)}
            </li>
          ))}
        </ol>
        </>
      )}
    </div>
  );
}
