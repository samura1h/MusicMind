import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Logo } from "@/components/AppShell";
import { Cover } from "@/components/Cover";
import { Button, Input, Label } from "@/components/ui";
import { useApp } from "@/store/app";
import { api } from "@/api/client";

export default function AuthPage({ mode }: { mode: "login" | "register" }) {
  const authenticate = useApp((s) => s.authenticate);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState(params.get("reason") ?? "");
  const spotify = useApp((s) => s.data?.integrations.spotify.enabled);
  const withSpotify = async () => {
    try {
      window.location.assign((await api<{ url: string }>("/auth/spotify/authorize")).url);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const albums = useApp((s) => s.data?.albums);
  const covers = (albums ?? []).filter((a) => a.coverUrl).slice(0, 35);
  const isLogin = mode === "login";

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email") ?? "");
    const pass = String(f.get("password") ?? "");
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Перевірте email: схоже, в ньому помилка.");
    if (pass.length < 8) return setError("Пароль має містити щонайменше 8 символів.");
    setError("");
    setBusy(true);
    const name = String(f.get("name") ?? "").trim();
    try {
      await authenticate(mode, isLogin ? { email, password: pass } : { email, password: pass, display_name: name || null });
      navigate("/");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(480px,1fr)_1.2fr]">
      <div className="grid place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <Logo />
        <h1 className="mt-10 text-4xl font-semibold">{isLogin ? "З поверненням" : "Створіть акаунт"}</h1>
        <p className="mt-2 text-ink-2">{isLogin ? "Ваші оцінки й профіль смаку чекають." : "Оцінюйте альбоми й дізнайтеся, з чого складається ваш смак."}</p>
        <Button className="mt-8 h-11 w-full" onClick={withSpotify} disabled={!spotify}>{isLogin ? "Увійти через Spotify" : "Зареєструватися через Spotify"}</Button>
        {!spotify && <p className="mt-2 text-sm text-ink-3">Запрацює, коли власник сайту додасть ключ Spotify.</p>}
        <p className="mt-6 text-center text-sm text-ink-3">або з email</p>
        <form onSubmit={submit} className="mt-4 grid gap-4" noValidate>
          {!isLogin && <div><Label htmlFor="name">Ім'я</Label><Input id="name" name="name" autoComplete="name" /></div>}
          <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" autoComplete="email" /></div>
          <div><Label htmlFor="password" hint={isLogin ? undefined : "мінімум 8 символів"}>Пароль</Label><Input id="password" name="password" type="password" autoComplete={isLogin ? "current-password" : "new-password"} /></div>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button variant="primary" type="submit" disabled={busy} className="mt-2 h-11">{isLogin ? "Увійти" : "Зареєструватися"}</Button>
        </form>
        <p className="mt-6 text-sm text-ink-2">
          {isLogin ? <>Ще немає акаунта? <Link to="/register" className="text-accent hover:underline">Зареєструватися</Link></> : <>Уже маєте акаунт? <Link to="/login" className="text-accent hover:underline">Увійти</Link></>}
        </p>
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
