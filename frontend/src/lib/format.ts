// Форматування для українського інтерфейсу.

const nf = new Intl.NumberFormat("uk-UA");
export const num = (n: number) => nf.format(n);

export const compact = (n: number) =>
  new Intl.NumberFormat("uk-UA", { notation: "compact", maximumFractionDigits: 1 }).format(n);

/** Рік альбому; 0 означає, що джерело його не вказало. */
export const year = (y: number) => (y ? String(y) : "рік невідомий");

export const score = (s: number) => s.toFixed(1).replace(".", ",");
export const decimal = (s: number, d = 2) => s.toFixed(d).replace(".", ",");
export const percent = (x: number) => `${Math.round(x * 100)}%`;

/** Українська множина: plural(5, ["оцінка", "оцінки", "оцінок"]) */
export function plural(n: number, forms: [string, string, string]) {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return forms[0];
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return forms[1];
  return forms[2];
}
export const count = (n: number, forms: [string, string, string]) => `${num(n)} ${plural(n, forms)}`;

/** Тривалість: «2 год 5 хв», «45 хв». */
export function duration(ms: number) {
  const minutes = Math.round(ms / 60_000);
  if (ms > 0 && minutes === 0) return "до 1 хв";
  const h = Math.floor(minutes / 60), m = minutes % 60;
  if (!h) return `${m} хв`;
  return m ? `${num(h)} год ${m} хв` : `${num(h)} год`;
}

export const date = (iso: string) =>
  new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "long" }).format(new Date(iso));

export const time = (iso: string) =>
  new Intl.DateTimeFormat("uk-UA", { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));

/** З роком: для історії, що тягнеться довше за рік. */
export const fullDate = (iso: string) =>
  new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));

/** Колір оцінки: одна помаранчева шкала від приглушеної до яскравої (не світлофор). */
export function scoreTone(s: number) {
  const t = Math.min(1, Math.max(0, (s - 0.5) / 4.5));
  // від #5a3527 до #ffb48a
  const mix = (a: number, b: number) => Math.round(a + (b - a) * t);
  const bg = `rgb(${mix(0x5a, 0xff)} ${mix(0x35, 0xb4)} ${mix(0x27, 0x8a)})`;
  const fg = t > 0.45 ? "#1c0e07" : "#f4eee7";
  return { bg, fg };
}
