// Підбір альбомів для оцінки оновлюється кожні 4 години: о 0, 4, 8… за UTC, як у backend/app/services/rounds.py.

const LENGTH = 4 * 3_600_000;

/** Номер поточного підбору. */
export const roundNow = (now = Date.now()) => Math.floor(now / LENGTH);

/** Коли почнеться наступний: «о 18:00» або «завтра о 02:00» за годинником людини. */
export function nextRound(now = Date.now()) {
  const at = new Date((roundNow(now) + 1) * LENGTH);
  const time = new Intl.DateTimeFormat("uk-UA", { hour: "2-digit", minute: "2-digit" }).format(at);
  return `${at.getDate() === new Date(now).getDate() ? "" : "завтра "}о ${time}`;
}
