import { useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Camera, LogOut } from "lucide-react";
import { api } from "@/api/client";
import { albumsById, artistsById, useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { PageHeader } from "@/components/AppShell";
import { DeleteAccount } from "@/components/DeleteAccount";
import { BirthDateInput } from "@/components/BirthDateInput";
import { ArtistPhoto } from "@/components/ArtistPhoto";
import { Backdrop } from "@/components/Backdrop";
import { Cover } from "@/components/Cover";
import { Avatar, Button, EmptyState, Input, Label, Textarea, TextLink, useToast } from "@/components/ui";
import { squarePhoto } from "@/lib/avatar";
import { count, fullDate } from "@/lib/format";

const BIO = 300;
const FACES = 7;

function Group({ id, title, desc, action, children }: { id: string; title: string; desc?: string; action?: ReactNode; children?: ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-line py-8 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 id={id} className="text-xl font-semibold">{title}</h2>
          {desc && <p className="mt-1 max-w-[56ch] text-sm text-ink-2">{desc}</p>}
        </div>
        {action}
      </div>
      {children && <div className="mt-5">{children}</div>}
    </section>
  );
}

const Row = ({ label, children, action }: { label: string; children: ReactNode; action?: ReactNode }) => (
  <div className="flex min-h-14 flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
    <div className="min-w-0">
      <dt className="text-sm text-ink-3">{label}</dt>
      <dd className="break-words">{children}</dd>
    </div>
    {action}
  </div>
);
const rows = "divide-y divide-line rounded-[var(--radius-lg)] border border-line bg-surface";

export default function SettingsPage() {
  const db = useDb();
  const toast = useToast();
  const { run, signOut, restoreDismissed, restoreSkipped } = useApp();
  const email = useApp((s) => s.data?.me?.email);
  const birthDate = useApp((s) => s.data?.me?.birthDate);
  const dismissed = useApp((s) => s.notInterested.length);
  const skipped = useApp((s) => s.skipped.length);
  const [busy, setBusy] = useState<"" | "photo" | "profile">("");
  const { me } = db;
  const saved = { name: me.displayName, nick: me.username, bio: me.bio ?? "", birth: birthDate ?? "" };
  const [form, setForm] = useState(saved);
  const picker = useRef<HTMLInputElement>(null);

  if (!db.signedIn) {
    return <EmptyState title="Увійдіть, щоб змінити налаштування" action={<TextLink to="/login">Увійти</TextLink>} />;
  }

  const changed = form.name !== saved.name || form.nick !== saved.nick || form.bio !== saved.bio || form.birth !== saved.birth;
  const perform = async (what: "photo" | "profile", action: () => Promise<unknown>, done: string) => {
    setBusy(what);
    if (await run(action)) toast(done);
    setBusy("");
  };
  const upload = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // щоб той самий файл можна було вибрати ще раз
    if (file) void perform("photo", async () => api("/users/me/avatar", "PUT", await squarePhoto(file)), "Фото оновлено");
  };
  const saveProfile = (e: FormEvent) => {
    e.preventDefault();
    if (!changed || busy) return;
    void perform("profile", () => api("/users/me", "PATCH", { display_name: form.name, username: form.nick, bio: form.bio, birth_date: form.birth || null }), "Профіль збережено");
  };

  const covers = me.favorites.flatMap((id) => albumsById.get(id) ?? []).slice(0, 4);
  const artists = db.favouriteArtists.map((id) => artistsById.get(id)!);

  return (
    <div>
      <PageHeader title="Налаштування" />
      <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-[320px_minmax(0,1fr)] lg:gap-14">
        <section aria-labelledby="preview" className="relative isolate overflow-hidden rounded-[var(--radius-lg)] border border-line bg-surface p-6 text-center shadow-[0_12px_32px_-8px_rgb(0_0_0/0.7)] lg:sticky lg:top-24">
          {covers[0] && <Backdrop album={covers[0]} />}
          <h2 id="preview" className="text-sm font-normal text-ink-2">Так вас бачать інші</h2>

          <input ref={picker} type="file" accept="image/jpeg,image/png,image/webp" onChange={upload} className="hidden" aria-label="Фото профілю" />
          <div className="relative mx-auto mt-5 w-32">
            <Avatar user={{ ...me, displayName: form.name.trim() || me.displayName }} size={128} />
            <button type="button" disabled={busy !== ""} onClick={() => picker.current?.click()} aria-label="Вибрати фото з пристрою"
              className="pressable absolute bottom-0 right-0 grid h-10 w-10 place-items-center rounded-full border border-line-strong bg-overlay text-ink hover:text-accent disabled:opacity-45">
              <Camera size={18} aria-hidden="true" />
            </button>
          </div>
          <p className="mt-4 break-words text-2xl font-semibold leading-tight tracking-[-0.02em]">{form.name.trim() || "Без імені"}</p>
          <p className="mt-1 break-all text-ink-3">@{form.nick || "нікнейм"}</p>
          <p className={`mt-3 whitespace-pre-line break-words text-[15px] ${form.bio.trim() ? "text-ink-2" : "text-ink-3"}`}>{form.bio.trim() || "Тут буде кілька слів про вас"}</p>
          {covers.length > 0 && (
            <div className="mt-5 grid grid-cols-4 gap-2" aria-hidden="true">{covers.map((a) => <Cover key={a.id} album={a} />)}</div>
          )}
          <p className="num mt-4 text-sm text-ink-3">
            {count(db.ratingsOf(me.id).length, ["оцінка", "оцінки", "оцінок"])} · {count(db.reviewsBy(me.id).length, ["рецензія", "рецензії", "рецензій"])}
          </p>

          <div className="mt-5 flex flex-wrap justify-center gap-2 border-t border-line pt-5">
            <Button size="sm" disabled={busy !== ""} onClick={() => picker.current?.click()}>
              {busy === "photo" ? "Зберігаємо…" : me.avatarUrl ? "Змінити фото" : "Завантажити фото"}
            </Button>
            {me.avatarUrl && (
              <Button size="sm" variant="ghost" disabled={busy !== ""} onClick={() => void perform("photo", () => api("/users/me/avatar", "DELETE"), "Фото прибрано")}>Прибрати</Button>
            )}
          </div>
        </section>

        <div className="min-w-0">
          <Group id="about" title="Про вас" desc="Ім'я, нікнейм і опис видно всім на вашій сторінці." action={<TextLink to={`/u/${me.username}`}>Мій профіль</TextLink>}>
            <form className="grid gap-5" onSubmit={saveProfile}>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
                <div>
                  <Label htmlFor="dn">Ім'я</Label>
                  <Input id="dn" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={80} autoComplete="name" required />
                </div>
                <div>
                  <Label htmlFor="un" hint="латиниця, цифри, _">Нікнейм</Label>
                  <Input id="un" value={form.nick} onChange={(e) => setForm({ ...form, nick: e.target.value.toLowerCase() })} pattern="[a-z0-9_]{3,32}" title="Від 3 до 32 символів: латиниця, цифри, _" autoComplete="username" autoCapitalize="none" spellCheck={false} required />
                </div>
              </div>
              <div>
                <Label htmlFor="bio" hint={`${form.bio.length} з ${BIO}`}>Про себе</Label>
                <Textarea id="bio" value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} maxLength={BIO} placeholder="Що слухаєте, з чого почали, який альбом радите всім" className="min-h-28" />
              </div>
              <div className="sm:w-1/2 sm:pr-2.5">
                <Label htmlFor="birth" hint="бачите лише ви">Дата народження</Label>
                <BirthDateInput id="birth" value={form.birth} onChange={(e) => setForm({ ...form, birth: e.target.value })} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="primary" type="submit" disabled={!changed || busy !== ""}>{busy === "profile" ? "Зберігаємо…" : "Зберегти"}</Button>
                {changed && busy !== "profile" && <Button variant="ghost" type="button" onClick={() => setForm(saved)}>Скасувати</Button>}
                <span role="status" className="text-sm text-ink-3">{changed ? "Є незбережені зміни" : ""}</span>
              </div>
            </form>
          </Group>

          <Group id="artists" title="Улюблені виконавці" desc="За ними добираємо поради, жанри в пошуку й альбом дня."
            action={artists.length > 0 && <Link to="/me/artists" className="pressable inline-flex h-8 items-center rounded-[var(--radius-sm)] border border-line bg-raised px-3 text-sm hover:border-line-strong hover:bg-overlay">Змінити вибір</Link>}>
            {artists.length ? (
              <ul className="grid grid-cols-4 gap-4 sm:grid-cols-8">
                {artists.slice(0, FACES).map((a) => (
                  <li key={a.id} className="min-w-0">
                    <Link to={`/artist/${a.id}`} className="group block text-center">
                      <ArtistPhoto artist={a} />
                      <span className="mt-2 block truncate text-xs text-ink-2 group-hover:text-accent" title={a.name}>{a.name}</span>
                    </Link>
                  </li>
                ))}
                {artists.length > FACES && (
                  <li><Link to="/me/artists" aria-label={`Ще ${artists.length - FACES}`} className="num grid aspect-square place-items-center rounded-full border border-line bg-surface text-ink-2 hover:border-line-strong hover:text-ink">+{artists.length - FACES}</Link></li>
                )}
              </ul>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-lg)] border border-dashed border-line-strong p-5">
                <p className="max-w-[44ch] text-ink-2">Ви ще нікого не вибрали. Кількох імен досить, щоб поради стали вашими.</p>
                <Link to="/me/artists" className="pressable inline-flex h-10 items-center rounded-[var(--radius-sm)] border border-line bg-raised px-4 hover:border-line-strong hover:bg-overlay">Вибрати виконавців</Link>
              </div>
            )}
          </Group>

          {dismissed + skipped > 0 && (
            <Group id="hidden" title="Приховані альбоми" desc="Їх не показуємо в порадах і на головній. Можна передумати.">
              <dl className={rows}>
                {dismissed > 0 && <Row label="Позначено «Не цікаво»" action={<Button size="sm" onClick={() => { restoreDismissed(); toast("Альбоми знову можуть з'явитися в порадах"); }}>Повернути</Button>}><span className="num">{count(dismissed, ["альбом", "альбоми", "альбомів"])}</span></Row>}
                {skipped > 0 && <Row label="Пропущено під час оцінювання" action={<Button size="sm" onClick={() => { restoreSkipped(); toast("Пропущені альбоми повернуто"); }}>Повернути</Button>}><span className="num">{count(skipped, ["альбом", "альбоми", "альбомів"])}</span></Row>}
              </dl>
            </Group>
          )}

          <Group id="account" title="Акаунт">
            <dl className={rows}>
              <Row label="Email, бачите лише ви">{email}</Row>
              <Row label="На MusicMind">з {fullDate(me.joined)}</Row>
              <Row label="Сеанс на цьому пристрої" action={
                <Button size="sm" onClick={async () => { await signOut(); window.location.assign("/"); }}><LogOut size={15} aria-hidden="true" /> Вийти</Button>
              }>Ви ввійшли як @{me.username}</Row>
            </dl>
          </Group>

          <Group id="delete" title="Видалити акаунт" desc="Разом з акаунтом зникнуть ваші оцінки, рецензії, списки й історія прослуховувань. Повернути їх не можна.">
            <DeleteAccount />
          </Group>
        </div>
      </div>
    </div>
  );
}
