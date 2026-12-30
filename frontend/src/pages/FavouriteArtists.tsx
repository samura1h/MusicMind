import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, X } from "lucide-react";
import { api } from "@/api/client";
import { artistsById, useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { Button, EmptyState, Input, Label, Skeleton, TextLink, useToast } from "@/components/ui";
import { cn } from "@/lib/cn";

const PAGE = 12;
const MAX = 30;

interface Genre { id: string; name: string; imageUrl: string }
interface Card { deezer: number; name: string; imageUrl: string | null }
/** Вибраний виконавець: уже з каталогу (id) або з Deezer. */
interface Pick { name: string; id?: string; deezer?: number; genre?: string }

const same = (a: { name: string }, b: { name: string }) => a.name.toLowerCase() === b.name.toLowerCase();
const failure = (e: unknown) => (e as Error).message;

function Photo({ card }: { card: Card }) {
  const [failed, setFailed] = useState(false);
  const shape = "aspect-square w-full rounded-full bg-raised";
  if (!card.imageUrl || failed) return <span aria-hidden="true" className={cn(shape, "grid place-items-center text-3xl font-semibold text-ink-3")}>{card.name[0]}</span>;
  return <img src={card.imageUrl} alt="" loading="lazy" onError={() => setFailed(true)} className={cn(shape, "object-cover")} />;
}

function Grid({ label, cards, picked, onToggle }: { label: string; cards: Card[]; picked: Pick[]; onToggle: (card: Card) => void }) {
  return (
    <ul aria-label={label} className="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-4 lg:grid-cols-6">
      {cards.map((card) => {
        const on = picked.some((p) => same(p, card));
        return (
          <li key={card.deezer} className="min-w-0">
            <button type="button" aria-pressed={on} onClick={() => onToggle(card)} className="pressable group block w-full">
              <span className={cn("relative block rounded-full", on && "ring-3 ring-accent ring-offset-2 ring-offset-ground")}>
                <Photo card={card} />
                {on && <span className="absolute bottom-0 right-0 grid h-7 w-7 place-items-center rounded-full bg-accent text-accent-ink"><Check size={16} aria-hidden="true" /></span>}
              </span>
              <span className="mt-2.5 block truncate text-center text-sm font-medium group-hover:text-accent">{card.name}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function GenreArtists({ genre, picked, onToggle }: { genre: Genre; picked: Pick[]; onToggle: (card: Card, genre: string) => void }) {
  const [state, setState] = useState<{ cards: Card[] | null; error: string }>({ cards: null, error: "" });
  const [shown, setShown] = useState(PAGE);

  useEffect(() => {
    let active = true;
    api<Card[]>(`/genres/${genre.id}/artists`).then(
      (cards) => active && setState({ cards, error: "" }),
      (e: unknown) => active && setState({ cards: null, error: failure(e) }));
    return () => { active = false; };
  }, [genre.id]);

  return (
    <section aria-labelledby={`genre-${genre.id}`} className="mt-10">
      <h2 id={`genre-${genre.id}`} className="mb-5 text-xl font-semibold">{genre.name}</h2>
      {state.error ? <p role="alert" className="text-sm text-warning">{state.error}</p>
        : !state.cards ? <Skeleton className="h-40" />
        : <Grid label={genre.name} cards={state.cards.slice(0, shown)} picked={picked} onToggle={(card) => onToggle(card, genre.id)} />}
      {state.cards && state.cards.length > shown && (
        <div className="mt-6 flex justify-center"><Button size="sm" onClick={() => setShown(shown + 2 * PAGE)} aria-label={`Показати ще: ${genre.name}`}>Показати ще</Button></div>
      )}
    </section>
  );
}

/** Жанри, а потім їхні виконавці: одразу після реєстрації з email (?new) або пізніше з налаштувань. */
export default function FavouriteArtistsPage() {
  const db = useDb();
  const { run, reload } = useApp();
  const navigate = useNavigate();
  const toast = useToast();
  const isNew = useSearchParams()[0].has("new");
  const [genres, setGenres] = useState<Genre[] | null>(null);
  const [error, setError] = useState("");
  const [chosen, setChosen] = useState<string[]>(db.genres);
  const [step, setStep] = useState<"genres" | "artists">("genres");
  const [picked, setPicked] = useState<Pick[]>(() => db.favouriteArtists.map((id) => ({ id, name: artistsById.get(id)!.name })));
  const [q, setQ] = useState("");
  const [found, setFound] = useState<{ q: string; cards: Card[]; error: string }>({ q: "", cards: [], error: "" });
  const [busy, setBusy] = useState(false);
  const term = q.trim();

  useEffect(() => {
    let active = true;
    api<Genre[]>("/genres").then((list) => active && setGenres(list), (e: unknown) => active && setError(failure(e)));
    return () => { active = false; };
  }, []);

  useEffect(() => { window.scrollTo(0, 0); }, [step]);

  useEffect(() => {
    if (term.length < 2) return;
    let active = true;
    const timer = setTimeout(() => {
      api<Card[]>(`/search/artists?q=${encodeURIComponent(term)}`).then(
        (cards) => active && setFound({ q: term, cards, error: "" }),
        (e: unknown) => active && setFound({ q: term, cards: [], error: failure(e) }));
    }, 400);
    return () => { active = false; clearTimeout(timer); };
  }, [term]);

  if (!db.signedIn) {
    return <EmptyState title="Увійдіть, щоб вибрати улюблених виконавців" action={<TextLink to="/login">Увійти</TextLink>} />;
  }

  const toggle = (card: Card, genre?: string) => {
    if (picked.some((p) => same(p, card))) return setPicked(picked.filter((p) => !same(p, card)));
    if (picked.length >= MAX) return toast(`Можна вибрати до ${MAX} виконавців`);
    setPicked([...picked, { name: card.name, deezer: card.deezer, genre }]);
  };

  const save = async () => {
    setBusy(true);
    const artists = picked.map(({ id, deezer, genre }) => (id ? { id } : { deezer, genre }));
    if (await run(() => api("/users/me/artists", "PUT", { artists, genres: chosen }))) {
      toast(picked.length ? "Збережено. Добираємо для вас музику" : "Список очищено");
      // Альбоми й схожих виконавців додає фонове завдання
      if (picked.length) for (const seconds of [20, 60, 150]) setTimeout(() => void reload(), seconds * 1000);
      navigate(isNew ? "/" : "/me/taste");
    }
    setBusy(false);
  };

  const leave = <Button variant="ghost" onClick={() => navigate(isNew ? "/" : "/settings")}>{isNew ? "Пропустити" : "Скасувати"}</Button>;
  const chips = picked.length > 0 && (
    <ul aria-label="Вибрані виконавці" className="mt-5 flex flex-wrap gap-2">
      {picked.map((p) => (
        <li key={p.name}>
          <button type="button" onClick={() => setPicked(picked.filter((x) => x !== p))} aria-label={`Прибрати: ${p.name}`}
            className="pressable inline-flex h-9 max-w-64 items-center gap-2 rounded-full border border-line bg-raised px-4 text-sm hover:border-line-strong">
            <span className="truncate">{p.name}</span> <X size={14} className="shrink-0" aria-hidden="true" />
          </button>
        </li>
      ))}
    </ul>
  );

  if (step === "genres") {
    return (
      <div>
        <PageHeader title="Яка музика вам подобається?">Виберіть один або кілька жанрів, а далі покажемо їхніх виконавців.</PageHeader>
        {error ? <p role="alert" className="text-warning">{error}</p> : !genres ? <Skeleton className="h-72" /> : (
          <ul aria-label="Жанри" className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {genres.map((g) => {
              const on = chosen.includes(g.id);
              return (
                <li key={g.id}>
                  <button type="button" aria-pressed={on} onClick={() => setChosen(on ? chosen.filter((x) => x !== g.id) : [...chosen, g.id])}
                    className={cn("pressable relative flex h-28 w-full items-start overflow-hidden rounded-[var(--radius-lg)] border bg-surface p-4 text-left", on ? "border-accent ring-1 ring-accent" : "border-line hover:border-line-strong")}>
                    <span className="relative z-10 text-lg font-semibold leading-tight [text-shadow:0_1px_6px_var(--color-ground)]">{g.name}</span>
                    <img src={g.imageUrl} alt="" loading="lazy" className="absolute -bottom-5 -right-5 h-20 w-20 rounded-full sm:h-24 sm:w-24 bg-raised object-cover" />
                    {on && <span className="absolute bottom-3 left-4 grid h-6 w-6 place-items-center rounded-full bg-accent text-accent-ink"><Check size={14} aria-hidden="true" /></span>}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        {chips}
        <div className="mt-10 flex flex-wrap items-center gap-3 border-t border-line pt-6">
          <Button variant="primary" disabled={!chosen.length && !picked.length} onClick={() => setStep("artists")}>Далі</Button>
          {leave}
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader title="Кого ви любите слухати?">Виберіть 5–10 виконавців, і MusicMind порадить схожу музику. Змінити вибір можна в налаштуваннях.</PageHeader>
      <div className="max-w-md">
        <Label htmlFor="artist-search">Знайти виконавця</Label>
        <Input id="artist-search" type="search" value={q} maxLength={100} onChange={(e) => setQ(e.target.value)} placeholder="Якщо його немає нижче" />
      </div>
      {chips}
      {term.length >= 2 && (
        <section aria-label="Результати пошуку" className="mt-8">
          {found.q !== term ? <p role="status" className="text-sm text-ink-3">Шукаємо…</p>
            : found.cards.length ? <Grid label="Знайдені виконавці" cards={found.cards} picked={picked} onToggle={(card) => toggle(card)} />
            : <p role="status" className="text-sm text-ink-2">{found.error || "Нікого не знайдено. Перевірте написання."}</p>}
        </section>
      )}
      {/* Під час пошуку жанри лише приховані: інакше вони завантажувалися б знову */}
      <div className={term.length >= 2 ? "hidden" : undefined}>
        {genres?.filter((g) => chosen.includes(g.id)).map((g) => <GenreArtists key={g.id} genre={g} picked={picked} onToggle={toggle} />)}
      </div>
      <div className="mt-10 flex flex-wrap items-center gap-3 border-t border-line pt-6">
        <Button variant="primary" disabled={busy || (!picked.length && !db.favouriteArtists.length)} onClick={() => void save()}>
          {busy ? "Зберігаємо…" : isNew ? "Готово" : "Зберегти"}
        </Button>
        <Button onClick={() => { setQ(""); setStep("genres"); }}>До жанрів</Button>
        {leave}
        <p className="num text-sm text-ink-3">Вибрано {picked.length}</p>
      </div>
    </div>
  );
}
