import { createContext, useCallback, useContext, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { score as fmtScore, scoreTone } from "@/lib/format";
import type { User } from "@/api/types";

/* ---------- Кнопка ---------- */

type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:bg-accent-hover font-semibold",
  secondary: "bg-raised text-ink border border-line hover:border-line-strong hover:bg-overlay",
  ghost: "text-ink-2 hover:text-ink hover:bg-raised",
  danger: "bg-danger/15 text-danger border border-danger/30 hover:bg-danger/25",
};

export function Button({
  variant = "secondary", size = "md", className, ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }) {
  return (
    <button
      {...props}
      className={cn(
        "pressable inline-flex items-center justify-center gap-2 rounded-[var(--radius-sm)] whitespace-nowrap select-none disabled:opacity-45 disabled:cursor-not-allowed",
        size === "md" ? "h-10 px-4 text-[15px]" : "h-8 px-3 text-sm",
        variants[variant], className,
      )}
    />
  );
}

/* ---------- Поля форми ---------- */

const fieldBase =
  "w-full rounded-[var(--radius-sm)] border border-line bg-surface px-3 text-ink placeholder:text-ink-3 transition-[border-color,box-shadow] duration-150 hover:border-line-strong focus:border-accent focus:outline-none focus:ring-3 focus:ring-accent/20";

export function Input({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...p} className={cn(fieldBase, "h-10", className)} />;
}

export function Textarea({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...p} className={cn(fieldBase, "min-h-32 py-2.5 leading-relaxed", className)} />;
}

export function Label({ children, htmlFor, hint }: { children: ReactNode; htmlFor: string; hint?: string }) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 flex items-baseline justify-between text-sm font-medium text-ink-2">
      {children}
      {hint && <span className="text-xs font-normal text-ink-3">{hint}</span>}
    </label>
  );
}

export function Select({ value, onChange, options, label, id }: {
  value: string; onChange: (v: string) => void; options: { value: string; label: string; group?: string }[]; label: string; id: string;
}) {
  const groups = [...new Set(options.flatMap((o) => o.group ?? []))];
  const show = (group?: string) => options.filter((o) => o.group === group).map((o) => <option key={o.value} value={o.value}>{o.label}</option>);
  return (
    <div className="flex flex-col">
      <label htmlFor={id} className="sr-only">{label}</label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn(fieldBase, "h-9 cursor-pointer appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%23bdb2a9%22 stroke-width=%222%22><path d=%22m6 9 6 6 6-6%22/></svg>')] bg-[length:14px] bg-[right_10px_center] bg-no-repeat pr-8 text-sm")}
      >
        {show()}
        {groups.map((g) => <optgroup key={g} label={g}>{show(g)}</optgroup>)}
      </select>
    </div>
  );
}

/* ---------- Сегментований перемикач (вкладки, періоди) ---------- */

export function Segmented<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-[var(--radius-sm)] border border-line bg-surface p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "pressable h-8 shrink-0 whitespace-nowrap rounded-[5px] text-sm",
            options.length > 3 ? "px-2 sm:px-3" : "px-3", // чотири вкладки мають уміститися на телефоні
            value === o.value ? "bg-overlay text-ink font-medium" : "text-ink-2 hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---------- Оцінка числом ---------- */

export function ScoreBadge({ value, size = "md", label }: { value: number; size?: "sm" | "md" | "lg"; label?: string }) {
  const { bg, fg } = scoreTone(value);
  const cls = { sm: "h-6 min-w-9 text-[13px] px-1.5", md: "h-8 min-w-11 text-[15px] px-2", lg: "h-14 min-w-20 text-[28px] px-3" }[size];
  return (
    <span
      className={cn("num inline-flex items-center justify-center rounded-[var(--radius-sm)] font-semibold tracking-tight", cls)}
      style={{ background: bg, color: fg }}
      aria-label={label ?? `Оцінка ${fmtScore(value)} з 5`}
    >
      {fmtScore(value)}
    </span>
  );
}

/* ---------- Аватар ---------- */

export function Avatar({ user, size = 32 }: { user: User; size?: number }) {
  const [broken, setBroken] = useState<string | null>(null);
  if (user.avatarUrl && user.avatarUrl !== broken) {
    return (
      <img
        src={user.avatarUrl} alt="" width={size} height={size} referrerPolicy="no-referrer"
        onError={() => setBroken(user.avatarUrl!)}
        className="shrink-0 rounded-full object-cover" style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className="inline-flex shrink-0 items-center justify-center rounded-full font-semibold"
      style={{
        width: size, height: size, fontSize: size * 0.42,
        background: `oklch(0.42 0.08 ${user.hue})`, color: `oklch(0.93 0.04 ${user.hue})`,
      }}
    >
      {user.displayName[0]}
    </span>
  );
}

export function UserLink({ user }: { user: User }) {
  return (
    <Link to={`/u/${user.username}`} className="font-medium text-ink hover:underline">
      {user.displayName}
    </Link>
  );
}

/* ---------- Порожній стан, скелетон, секція ---------- */

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-[var(--radius-md)] border border-dashed border-line px-6 py-8">
      <span className="text-ink-3">{icon}</span>
      <div>
        <p className="font-semibold text-ink">{title}</p>
        {children && <p className="mt-1 max-w-[52ch] text-sm text-ink-2">{children}</p>}
      </div>
      {action}
    </div>
  );
}

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("skeleton rounded-[var(--radius-sm)]", className)} />;

export function Section({ title, action, children, className }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("mt-12 first:mt-0", className)}>
      <div className="mb-4 flex items-end justify-between gap-4">
        <h2 className="text-xl font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function TextLink({ to, children }: { to: string; children: ReactNode }) {
  return <Link to={to} className="text-sm text-ink-2 hover:text-accent">{children}</Link>;
}

/* ---------- Сповіщення (toast) ---------- */

const ToastCtx = createContext<(msg: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; msg: string }[]>([]);
  const push = useCallback((msg: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x.slice(-2), { id, msg }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 3200);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-20 z-50 flex flex-col items-center gap-2 md:bottom-6">
        {items.map((t) => (
          <div
            key={t.id}
            className="rounded-[var(--radius-md)] border border-line-strong bg-overlay px-4 py-2.5 text-sm text-ink shadow-[0_12px_32px_-8px_rgb(0_0_0/0.7)] transition-[opacity,transform] duration-400 starting:translate-y-3 starting:opacity-0"
          >
            {t.msg}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
