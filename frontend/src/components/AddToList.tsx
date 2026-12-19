import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { useDb } from "@/api/db";
import { useApp } from "@/store/app";
import { Button, Input, Select, useToast } from "@/components/ui";

export function AddToList({ albumId }: { albumId: string }) {
  const db = useDb();
  const run = useApp((s) => s.run);
  const toast = useToast();
  const mine = db.lists.filter((l) => l.userId === db.me.id);
  if (!mine.length) return null;

  const add = async (listId: string) => {
    const list = mine.find((l) => l.id === listId);
    if (!list) return;
    if (list.items.some((i) => i.albumId === albumId)) return toast("Альбом уже в цьому списку");
    const items = [...list.items, { albumId }].map((i) => ({ album_id: i.albumId, note: "note" in i ? i.note : null }));
    if (await run(() => api(`/lists/${listId}/items`, "PUT", items))) toast(`Додано до «${list.title}»`);
  };

  return (
    <Select id="add-to-list" label="Додати в список" value="" onChange={add}
      options={[{ value: "", label: "Додати в список…" }, ...mine.map((l) => ({ value: l.id, label: l.title }))]} />
  );
}

export function NewList() {
  const [title, setTitle] = useState("");
  const [ranked, setRanked] = useState(false);
  const run = useApp((s) => s.run);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (title.trim() && (await run(() => api("/lists", "POST", { title: title.trim(), is_ranked: ranked })))) setTitle("");
  };
  return (
    <form onSubmit={submit} className="mb-5 flex max-w-xl flex-wrap items-center gap-3">
      <label htmlFor="list-title" className="sr-only">Назва нового списку</label>
      <Input id="list-title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} placeholder="Назва нового списку" className="min-w-52 flex-1" />
      <label className="flex items-center gap-2 text-sm text-ink-2"><input type="checkbox" checked={ranked} onChange={(e) => setRanked(e.target.checked)} /> з місцями</label>
      <Button type="submit" variant="primary" disabled={!title.trim()}>Створити</Button>
    </form>
  );
}
