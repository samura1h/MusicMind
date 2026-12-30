import type { Album, TagWeight } from "@/api/types";

// Той самий список, що в backend/app/services/families.py.
// Порядок важливий: «rap metal» — метал, «hardcore hip hop» — хіп-хоп, «pop rock» — рок, «dream pop» — інді
const FAMILIES: [string, RegExp][] = [
  ["Метал", /metal|thrash|grind|gorenoise/],
  ["Хіп-хоп", /hip.?hop|gangsta|g-funk|jazz rap|conscious|boom bap|\brap$|^trap$|grime|drill/],
  ["Інді", /indie|shoegaze|dream pop|jangle|lo-fi/],
  ["Панк", /punk|hardcore|emo|screamo/],
  ["Рок", /rock|rapcore|grunge|britpop|^alternative$|glam|new wave/],
  ["K-pop", /k-pop/],
  ["Електронна", /electronic|techno|house|ambient|idm|trip hop|downtempo|dubstep|garage|industrial|trance|edm|^dance$/],
  ["R&B і соул", /r&b|soul|funk|disco|go-go/],
  ["Джаз", /jazz|bebop|swing/],
  ["Класична", /classical|orchestral|baroque$/],
  ["Фолк", /folk|singer-songwriter/],
  ["Блюз", /blues/],
  ["Реггі", /reggae|ska$|dub$/],
  ["Кантрі", /country|americana/],
  ["Поп", /pop|adult contemporary/],
];
export const OTHER = "Інше";

/** Група, до якої належить піджанр. */
export const familyOf = (tag: string) => FAMILIES.find(([, pattern]) => pattern.test(tag))?.[0] ?? OTHER;

/** Одна основна група альбому чи артиста: теги однієї групи додаються, перемагає найвагоміша. */
export function genreFamily({ tags }: { tags: TagWeight[] }): string {
  const weights = new Map<string, number>();
  for (const { tag, weight } of tags) {
    const family = familyOf(tag);
    if (family !== OTHER) weights.set(family, (weights.get(family) ?? 0) + weight);
  }
  return [...weights].sort((a, b) => b[1] - a[1])[0]?.[0] ?? OTHER;
}

/** Жанри з першого вибору після реєстрації (backend/app/services/genres.py) і їхні групи; «Українська» — не група. */
const CHOICES: Record<string, string> = {
  rock: "Рок", pop: "Поп", hiphop: "Хіп-хоп", metal: "Метал", indie: "Інді", electronic: "Електронна", jazz: "Джаз", rnb: "R&B і соул",
  punk: "Панк", classical: "Класична", folk: "Фолк", blues: "Блюз", reggae: "Реггі", country: "Кантрі", kpop: "K-pop",
};
export const MAIN_GENRES = Object.values(CHOICES);
export const chosenFamilies = (keys: string[]) => keys.flatMap((k) => CHOICES[k] ?? []);

/** Ті самі ваги, але за групами: як і в genreFamily, теги однієї групи додаються. */
export function familyTags(tags: TagWeight[]): TagWeight[] {
  const weights = new Map<string, number>();
  for (const { tag, weight } of tags) weights.set(familyOf(tag), (weights.get(familyOf(tag)) ?? 0) + weight);
  weights.delete(OTHER);
  return [...weights].map(([tag, weight]) => ({ tag, weight }));
}

/** Осі графіка: спершу те, що в людини вже є, а вільні місця займають `rest` з нулем. */
export function axes(values: Record<string, number>, rest: string[], size = 8): [string, number][] {
  const own = Object.entries(values).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).slice(0, size);
  const free = [...new Set(rest)].filter((x) => !own.some(([tag]) => tag === x)).slice(0, size - own.length);
  return [...own, ...free.map((x): [string, number] => [x, 0])];
}

/** Помітний жанр альбому. Найвагоміший рахуємо завжди: у щойно доданих альбомів вага лише приблизна. */
export const hasTag = (album: Album, tag: string) => {
  const own = album.tags.find((t) => t.tag === tag);
  return own !== undefined && (own.weight >= 50 || album.tags.every((t) => t.weight <= own.weight));
};

/** Піджанри для випадного списку, зібрані за групами. */
export const genreOptions = (tags: string[]) => tags
  .map((tag) => ({ value: tag, label: tag, group: familyOf(tag) }))
  .sort((a, b) => Number(a.group === OTHER) - Number(b.group === OTHER) || a.group.localeCompare(b.group, "uk") || a.label.localeCompare(b.label));
