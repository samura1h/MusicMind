import { useEffect } from "react";
import { useApp } from "@/store/app";

/** Деталі альбому, який зараз на екрані: undefined — ще завантажуються, null — не вдалося. */
export function useDetails(albumId: string) {
  const watch = useApp((s) => s.watchDetails);
  useEffect(() => watch(albumId), [albumId, watch]);
  return useApp((s) => s.details[albumId]);
}
