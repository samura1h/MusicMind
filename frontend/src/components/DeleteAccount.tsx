import { useState, type FormEvent } from "react";
import { Button, Input, Label } from "@/components/ui";
import { useApp } from "@/store/app";

/** Видалення акаунта: окремий крок і пароль, бо повернути дані не можна. */
export function DeleteAccount() {
  const deleteAccount = useApp((s) => s.deleteAccount);
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!open) return <Button variant="danger" onClick={() => setOpen(true)}>Видалити акаунт</Button>;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await deleteAccount(password);
      window.location.assign("/");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  return (
    <form onSubmit={submit} className="max-w-md rounded-[var(--radius-lg)] border border-danger/30 bg-surface p-5">
      <Label htmlFor="delete-password">Щоб підтвердити, введіть пароль</Label>
      <Input id="delete-password" type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="danger" type="submit" disabled={!password || busy}>{busy ? "Видаляємо…" : "Видалити назавжди"}</Button>
        <Button variant="ghost" type="button" disabled={busy} onClick={() => { setOpen(false); setPassword(""); setError(""); }}>Скасувати</Button>
      </div>
    </form>
  );
}
