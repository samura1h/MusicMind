import { useEffect, type ReactNode } from "react";
import { useApp } from "@/store/app";
import { Button, EmptyState } from "@/components/ui";

/** Перед першим показом відновлює сесію й завантажує дані. */
export function Boot({ children }: { children: ReactNode }) {
  const ready = useApp((s) => s.data !== null);
  const error = useApp((s) => s.loadError);
  const load = useApp((s) => s.load);

  useEffect(() => {
    load();
  }, [load]);

  if (ready) return children;
  return (
    <div className="grid min-h-dvh place-items-center px-4">
      {error ? (
        <EmptyState title={error} action={<Button size="sm" onClick={load}>Спробувати ще раз</Button>}>
          Перевірте, що бекенд запущений: docker compose up -d
        </EmptyState>
      ) : (
        <p className="text-ink-2" role="status">Завантажуємо…</p>
      )}
    </div>
  );
}
