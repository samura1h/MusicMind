import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { BarChart3, Compass, Home, LogIn, Search, Settings, Shield, Sparkles, UserRound } from "lucide-react";
import { useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { cn } from "@/lib/cn";
import { Avatar, useToast } from "./ui";
import { Player } from "./Player";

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

const nav = [
  { to: "/", label: "Головна", icon: Home, end: true },
  { to: "/search", label: "Пошук", icon: Search },
  { to: "/charts", label: "Чарти", icon: BarChart3 },
  { to: "/me/discover", label: "Для вас", icon: Compass },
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
  const [q, setQ] = useState(new URLSearchParams(location.search).get("q") ?? "");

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
        placeholder="Альбом, артист або жанр"
        className="h-10 w-full rounded-full border border-line bg-surface pl-10 pr-10 text-[15px] text-ink placeholder:text-ink-3 transition-[border-color] duration-150 hover:border-line-strong focus:border-accent focus:outline-none"
      />
      <kbd className="absolute right-3 top-1/2 hidden -translate-y-1/2 rounded border border-line px-1.5 text-xs text-ink-3 md:block">/</kbd>
    </form>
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
                <span className="num block text-xs text-ink-3">{db.ratingsOf(db.me.id).length} оцінок</span>
              </span>
            </Link>
          ) : (
            <Link to="/login" className="flex h-10 items-center gap-2 rounded-[var(--radius-sm)] px-3 text-ink-2 hover:bg-raised"><LogIn size={18} /> Увійти</Link>
          )}
        </div>
      </aside>

      <div className="min-w-0 pb-20 md:pb-0">
        <header className="sticky top-0 z-30 border-b border-line bg-ground/85 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-[1180px] items-center gap-4 px-4 md:px-8">
            <Logo className="md:hidden" />
            <div className="hidden flex-1 md:block"><SearchBox /></div>
            <Link to="/search" className="ml-auto text-ink-2 md:hidden" aria-label="Пошук"><Search size={20} /></Link>
          </div>
        </header>
        <main id="main" className="relative isolate mx-auto max-w-[1180px] px-4 py-8 md:px-8 md:py-10">
          <div key={pathname} className="page-enter"><Outlet /></div>
        </main>
        <Footer />
      </div>

      <Player />

      {/* Нижня навігація (телефон) */}
      <nav aria-label="Основна навігація" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-line bg-rail/95 backdrop-blur-md md:hidden">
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
        теги й статистика: <a className="underline hover:text-ink-2" href="https://www.last.fm" target="_blank" rel="noreferrer">Last.fm</a>
        {" "}· обкладинки демо-альбомів: Apple iTunes і Deezer
      </p>
      <p className="mt-1">Демо-акаунти, їхні оцінки й рецензії вигадані для прикладу.</p>
    </footer>
  );
}

export function PageHeader({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-3xl font-semibold md:text-[40px] md:leading-[1.1]">{title}</h1>
        {children && <p className="mt-2 max-w-[62ch] text-ink-2">{children}</p>}
      </div>
      {actions}
    </div>
  );
}
