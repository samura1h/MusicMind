import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { BarChart3, Bell, Home, LogIn, Search, Settings, Shield, Sparkles, UserRound } from "lucide-react";
import { useDb } from "@/api/db";
import type { Album } from "@/api/types";
import { useApp } from "@/store/app";
import { cn } from "@/lib/cn";
import { count } from "@/lib/format";
import { Avatar, useToast } from "./ui";
import { Backdrop, WarmLight } from "./Backdrop";
import { CoverFan, useMyCovers } from "./CoverFan";

export function Logo({ className }: { className?: string }) {
  return (
    <Link to="/" className={cn("inline-flex items-center gap-2.5 font-semibold tracking-tight text-ink", className)} aria-label="MusicMind, на головну">
      <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
        <circle cx="16" cy="16" r="13" fill="none" stroke="var(--color-accent)" strokeWidth="2.2" />
        <circle cx="16" cy="16" r="7.5" fill="none" stroke="var(--color-accent)" strokeWidth="1.4" opacity=".55" />
        <circle cx="16" cy="16" r="2.4" fill="var(--color-accent)" />
      </svg>
      <span className="text-[17px]">MusicMind</span>
    </Link>
  );
}

/** Після оновлення сайту відкрита вкладка працює на старому коді: під час переходу перевіряємо й перезавантажуємо. */
async function reloadIfOutdated() {
  const current = document.querySelector<HTMLScriptElement>('script[type="module"][src^="/assets/"]')?.getAttribute("src");
  if (!current) return; // режим розробки
  try {
    const response = await fetch("/index.html", { cache: "no-store" });
    const html = await response.text();
    if (response.ok && html.includes("/assets/") && !html.includes(current)) window.location.reload();
  } catch {
    // немає мережі: лишаємось на поточній версії
  }
}

const nav = [
  { to: "/", label: "Головна", icon: Home, end: true },
  { to: "/search", label: "Пошук", icon: Search },
  { to: "/charts", label: "Чарти", icon: BarChart3 },
  { to: "/me/taste", label: "Мій смак", icon: Sparkles },
];

function RailLink({ to, label, icon: Icon, end }: { to: string; label: string; icon: typeof Home; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) => cn(
        "pressable flex h-10 items-center gap-3 rounded-[var(--radius-sm)] px-3 text-[15px]",
        isActive ? "bg-accent-soft font-medium text-ink" : "text-ink-2 hover:bg-raised hover:text-ink",
      )}
    >
      {({ isActive }) => (
        <>
          <Icon size={18} aria-hidden="true" className={isActive ? "text-accent" : undefined} />
          {label}
        </>
      )}
    </NavLink>
  );
}

function SearchBox() {
  const navigate = useNavigate();
  const location = useLocation();
  const ref = useRef<HTMLInputElement>(null);
  const inUrl = new URLSearchParams(location.search).get("q") ?? "";
  const [q, setQ] = useState(inUrl);
  // Запит міг змінитися не звідси: кнопка жанру, «Назад» у браузері
  useEffect(() => {
    if (location.pathname === "/search") setQ(inUrl);
  }, [location.pathname, inUrl]);

  // Клавіша «/» фокусує пошук з будь-якої сторінки (без анімації — дія часта)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA"].includes(el.tagName)) {
        e.preventDefault();
        ref.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    navigate(`/search?q=${encodeURIComponent(q)}`);
  };

  return (
    <form role="search" onSubmit={submit} className="relative w-full max-w-md">
      <Search size={17} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-3" aria-hidden="true" />
      <label htmlFor="global-search" className="sr-only">Пошук альбомів, артистів і людей</label>
      <input
        ref={ref}
        id="global-search"
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          if (location.pathname === "/search") navigate(`/search?q=${encodeURIComponent(e.target.value)}`, { replace: true });
        }}
        placeholder="Пісня, гурт або альбом"
        className="h-10 w-full rounded-full border border-line bg-surface pl-10 pr-10 text-[15px] text-ink placeholder:text-ink-3 transition-[border-color] duration-150 hover:border-line-strong focus:border-accent focus:outline-none"
      />
      <kbd className="absolute right-3 top-1/2 hidden -translate-y-1/2 rounded border border-line px-1.5 text-xs text-ink-3 md:block">/</kbd>
    </form>
  );
}

/** Дзвіночок із кількістю нових сповіщень; перевіряємо щохвилини. */
function Notices() {
  const unread = useApp((s) => s.unread);
  const check = useApp((s) => s.checkNotifications);
  useEffect(() => {
    void check();
    const timer = setInterval(() => void check(), 60_000);
    return () => clearInterval(timer);
  }, [check]);
  return (
    <Link to="/me/notifications" className="relative grid h-10 w-10 shrink-0 place-items-center rounded-full text-ink-2 hover:bg-raised hover:text-ink"
      aria-label={unread ? `Сповіщення, нових: ${unread}` : "Сповіщення"}>
      <Bell size={20} aria-hidden="true" />
      {unread > 0 && <span aria-hidden="true" className="num absolute right-0.5 top-0.5 grid h-[18px] min-w-[18px] place-items-center rounded-full bg-accent px-1 text-[11px] font-semibold text-accent-ink">{unread > 9 ? "9+" : unread}</span>}
    </Link>
  );
}

export function AppShell() {
  const db = useDb();
  const problem = useApp((s) => s.problem);
  const signedIn = db.signedIn;
  const toast = useToast();
  const profilePath = signedIn ? `/u/${db.me.username}` : "/login";

  useEffect(() => {
    if (problem) {
      toast(problem);
      useApp.setState({ problem: "" });
    }
  }, [problem, toast]);
  const { pathname } = useLocation();

  // Фігурні дужки обов'язкові: у нових браузерах scrollTo повертає Promise,
  // а React сприйняв би його як функцію очищення ефекту.
  useEffect(() => {
    window.scrollTo(0, 0);
    void reloadIfOutdated();
  }, [pathname]);

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[236px_1fr] md:bg-[linear-gradient(to_right,var(--color-rail)_235px,var(--color-line)_235px,var(--color-line)_236px,transparent_236px)]">
      {/* Бічна панель (комп'ютер) */}
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-rail px-3 py-5 md:flex">
        <Logo className="px-3" />
        <nav aria-label="Основна навігація" className="mt-8 flex flex-col gap-0.5">
          {nav.map((n) => <RailLink key={n.to} {...n} />)}
        </nav>
        <div className="mt-6 border-t border-line pt-4 flex flex-col gap-0.5">
          <RailLink to={profilePath} label="Профіль" icon={UserRound} />
          <RailLink to="/settings" label="Налаштування" icon={Settings} />
          {db.me.role !== "user" && <RailLink to="/admin" label="Модерація" icon={Shield} />}
        </div>
        <div className="mt-auto">
          {signedIn ? (
            <Link to={`/u/${db.me.username}`} className="flex items-center gap-3 rounded-[var(--radius-sm)] px-2 py-2 hover:bg-raised">
              <Avatar user={db.me} size={32} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{db.me.displayName}</span>
                <span className="num block text-xs text-ink-3">{count(db.ratingsOf(db.me.id).length, ["оцінка", "оцінки", "оцінок"])}</span>
              </span>
            </Link>
          ) : (
            <Link to="/login" className="flex h-10 items-center gap-2 rounded-[var(--radius-sm)] px-3 text-ink-2 hover:bg-raised"><LogIn size={18} /> Увійти</Link>
          )}
        </div>
      </aside>

      <div className="min-w-0 overflow-x-clip pb-[calc(5rem+env(safe-area-inset-bottom))] md:pb-0">
        <header className="sticky top-0 z-30 border-b border-line bg-ground/85 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-[1180px] items-center gap-4 px-4 md:px-8">
            <Logo className="md:hidden" />
            <div className="hidden flex-1 md:block"><SearchBox /></div>
            <div className="ml-auto flex items-center gap-1">
              <Link to="/search" className="grid h-10 w-10 place-items-center text-ink-2 md:hidden" aria-label="Пошук"><Search size={20} /></Link>
              {signedIn && <Notices key={db.me.id} />}
              {db.me.role !== "user" && <Link to="/admin" className="grid h-10 w-10 place-items-center text-ink-2 md:hidden" aria-label="Модерація"><Shield size={20} /></Link>}
              <Link to="/settings" className="grid h-10 w-10 place-items-center text-ink-2 md:hidden" aria-label="Налаштування"><Settings size={20} /></Link>
            </div>
          </div>
        </header>
        <main id="main" className="relative isolate mx-auto max-w-[1180px] px-4 py-8 md:px-8 md:py-10">
          <div key={pathname} className="page-enter"><Outlet /></div>
        </main>
        <Footer />
      </div>

      <WarmLight />

      {/* Нижня навігація (телефон) */}
      <nav aria-label="Основна навігація" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-line bg-rail/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden">
        {[...nav.slice(0, 4), { to: profilePath, label: "Профіль", icon: UserRound, end: false }].map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => cn("flex h-16 flex-col items-center justify-center gap-1 text-[11px]", isActive ? "text-accent" : "text-ink-3")}>
            <Icon size={20} aria-hidden="true" />{label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function Footer() {
  return (
    <footer className="mx-auto max-w-[1180px] border-t border-line px-4 py-8 text-sm text-ink-3 md:px-8">
      <p>
        Метадані: <a className="underline hover:text-ink-2" href="https://musicbrainz.org" target="_blank" rel="noreferrer">MusicBrainz</a> ·
        обкладинки: <a className="underline hover:text-ink-2" href="https://coverartarchive.org" target="_blank" rel="noreferrer">Cover Art Archive</a> ·
        популярність і фото артистів: <a className="underline hover:text-ink-2" href="https://www.deezer.com" target="_blank" rel="noreferrer">Deezer</a>
        {" "}· обкладинки демо-альбомів: Apple iTunes і Deezer
      </p>
      <p className="mt-1">Демо-акаунти, їхні оцінки й рецензії вигадані для прикладу.</p>
    </footer>
  );
}

/** Шапка сторінки зі світлом обкладинки: `glow` — чия обкладинка світить (типово своя для кожного розділу), `covers` — віяло праворуч. */
export function PageHeader({ title, children, actions, glow, covers }: { title: string; children?: ReactNode; actions?: ReactNode; glow?: Album; covers?: Album[] }) {
  const mine = useMyCovers();
  const light = glow ?? covers?.[0] ?? mine[[...title].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % mine.length];
  const text = (
    <div className="min-w-0">
      <h1 className="text-3xl font-semibold md:text-5xl md:leading-[1.05]">{title}</h1>
      {children && <p className="mt-3 max-w-[62ch] text-ink-2">{children}</p>}
      {covers && actions && <div className="mt-6">{actions}</div>}
    </div>
  );
  return (
    <>
      {light && <Backdrop key={light.id} album={light} page />}
      <div className={cn("mb-8 flex justify-between gap-x-8 gap-y-4", covers ? "items-center" : "flex-wrap items-end")}>
        {text}
        {covers ? <CoverFan albums={covers} max={5} /> : actions}
      </div>
    </>
  );
}
