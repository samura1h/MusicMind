import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { Button, Input, Label } from "@/components/ui";
import { AuthLayout } from "@/pages/Auth";
import { useApp } from "@/store/app";

/** Забутий пароль: просимо посилання на email. */
export function ForgotPage() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sentTo, setSentTo] = useState("");
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email") ?? "").trim();
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError("Перевірте email: схоже, в ньому помилка.");
    setError("");
    setBusy(true);
    try {
      await api("/auth/forgot", "POST", { email });
      setSentTo(email);
    } catch (err) {
      setError((err as Error).message);
    }
    setBusy(false);
  };
  const back = <p className="mt-6 text-sm text-ink-2"><Link to="/login" className="text-accent hover:underline">Повернутися до входу</Link></p>;
  if (sentTo) {
    return (
      <AuthLayout title="Перевірте пошту" desc={`Якщо акаунт ${sentTo} існує, ми надіслали туди посилання. Воно діє одну годину.`}>
        <p role="status" className="mt-6 text-sm text-ink-2">Листа немає? Подивіться у «Спамі» або спробуйте ще раз за кілька хвилин.</p>
        {back}
      </AuthLayout>
    );
  }
  return (
    <AuthLayout title="Забули пароль?" desc="Вкажіть email акаунта, і ми надішлемо посилання для нового пароля.">
      <form onSubmit={submit} className="mt-8 grid gap-4" noValidate>
        <div><Label htmlFor="email">Email</Label><Input id="email" name="email" type="email" autoComplete="email" /></div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button variant="primary" type="submit" disabled={busy} className="mt-2 h-11">{busy ? "Надсилаємо…" : "Надіслати посилання"}</Button>
      </form>
      {back}
    </AuthLayout>
  );
}

/** Новий пароль за посиланням з листа; токен у частині адреси після #. */
export function ResetPage() {
  const authenticate = useApp((s) => s.authenticate);
  const navigate = useNavigate();
  const [token] = useState(() => window.location.hash.slice(1));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const password = String(f.get("password") ?? "");
    if (password.length < 8) return setError("Пароль має містити щонайменше 8 символів.");
    if (password !== f.get("again")) return setError("Паролі не збігаються.");
    setError("");
    setBusy(true);
    try {
      await authenticate("reset", { token, password });
      navigate("/", { replace: true });
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  return (
    <AuthLayout title="Новий пароль" desc="Після зміни ви вийдете з акаунта на всіх інших пристроях.">
      <form onSubmit={submit} className="mt-8 grid gap-4" noValidate>
        <div><Label htmlFor="password" hint="мінімум 8 символів">Новий пароль</Label><Input id="password" name="password" type="password" autoComplete="new-password" maxLength={72} /></div>
        <div><Label htmlFor="again">Ще раз</Label><Input id="again" name="again" type="password" autoComplete="new-password" maxLength={72} /></div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button variant="primary" type="submit" disabled={busy} className="mt-2 h-11">Зберегти пароль</Button>
      </form>
      <p className="mt-6 text-sm text-ink-2"><Link to="/forgot" className="text-accent hover:underline">Надіслати нове посилання</Link></p>
    </AuthLayout>
  );
}
