import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Logo } from "@/components/AppShell";
import { Cover } from "@/components/Cover";
import { BirthDateInput, validBirthDate } from "@/components/BirthDateInput";
import { Button, Input, Label } from "@/components/ui";
import { useApp } from "@/store/app";

/** Форма ліворуч, стіна обкладинок праворуч. */
export function AuthLayout({ title, desc, children }: { title: string; desc: string; children: ReactNode }) {
  const albums = useApp((s) => s.data?.albums);
  const covers = (albums ?? []).filter((a) => a.coverUrl).slice(0, 35);
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(480px,1fr)_1.2fr]">
      <div className="grid place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <Logo />
        <h1 className="mt-10 text-4xl font-semibold">{title}</h1>
        <p className="mt-2 break-words text-ink-2">{desc}</p>
        {children}
      </div>
      </div>
      {/* Стіна обкладинок з каталогу */}
      <div aria-hidden="true" className="sticky top-0 hidden h-dvh overflow-hidden border-l border-line lg:block">
        <div className="absolute left-1/2 top-1/2 grid w-[125%] -translate-x-1/2 -translate-y-1/2 -rotate-6 grid-cols-5 gap-4">
          {covers.map((a) => <Cover key={a.id} album={a} priority />)}
        </div>
        <div className="absolute inset-0 bg-gradient-to-r from-ground via-ground/40 to-ground/20" />
      </div>
    </div>
  );
}

export default function AuthPage({ mode }: { mode: "login" | "register" }) {
  const authenticate = useApp((s) => s.authenticate);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const isLogin = mode === "login";

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email") ?? "");
    const pass = String(f.get("password") ?? "");
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Перевірте email: схоже, в ньому помилка.");
    if (pass.length < 8) return setError("Пароль має містити щонайменше 8 символів.");
    const birth = String(f.get("birth") ?? "");
    if (birth && !validBirthDate(birth)) return setError("Перевірте дату народження.");
    setError("");
    setBusy(true);
    const name = String(f.get("name") ?? "").trim();
    try {
      await authenticate(mode, isLogin ? { email, password: pass } : { email, password: pass, display_name: name || null, birth_date: birth || null });
      navigate(isLogin ? "/" : "/me/artists?new");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={isLogin ? "З поверненням" : "Створіть акаунт"}
      desc={isLogin ? "Ваші оцінки й профіль смаку чекають." : "Оцінюйте альбоми й дізнайтеся, з чого складається ваш смак."}>
        <form onSubmit={submit} className="mt-8 grid gap-4" noValidate>
          {!isLogin && <div><Label htmlFor="name">Ім'я</Label><Input id="name" name="name" autoComplete="name" /></div>}
          <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" autoComplete="email" /></div>
          <div><Label htmlFor="password" hint={isLogin ? undefined : "мінімум 8 символів"}>Пароль</Label><Input id="password" name="password" type="password" autoComplete={isLogin ? "current-password" : "new-password"} /></div>
          {!isLogin && <div><Label htmlFor="birth" hint="необов'язково, бачите лише ви">Дата народження</Label><BirthDateInput id="birth" name="birth" /></div>}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button variant="primary" type="submit" disabled={busy} className="mt-2 h-11">{isLogin ? "Увійти" : "Зареєструватися"}</Button>
        </form>
        {isLogin && <p className="mt-6 text-sm"><Link to="/forgot" className="text-accent hover:underline">Забули пароль?</Link></p>}
        <p className={`text-sm text-ink-2 ${isLogin ? "mt-2" : "mt-6"}`}>
          {isLogin ? <>Ще немає акаунта? <Link to="/register" className="text-accent hover:underline">Зареєструватися</Link></> : <>Уже маєте акаунт? <Link to="/login" className="text-accent hover:underline">Увійти</Link></>}
        </p>
    </AuthLayout>
  );
}
