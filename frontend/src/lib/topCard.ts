// Картка «Топ 5»: платівка, складена з обкладинок. Малюємо на canvas, щоб її можна було зберегти як фото.

export interface CardItem { title: string; artist: string; coverUrl: string | null; color: string }
export interface CardData { name: string; username: string; avatarUrl?: string | null; albums: CardItem[]; songs: CardItem[] }

export const CARD_WIDTH = 1080;
export const CARD_HEIGHT = 1920;
export const INK = "#F4EEE7", INK_2 = "#BDB2A9", INK_3 = "#8F847C", ACCENT = "#FF7A45", GROUND = "#100E0D";
export const FONT = '"Onest Variable", sans-serif';
const TAU = Math.PI * 2;
export const PAD = 72;
const DISC = { x: 540, y: 725, r: 468 };

/** Через fetch, а не <img src>: інакше браузер заборонить зберегти canvas з чужими картинками. */
export async function load(url?: string | null): Promise<HTMLImageElement | null> {
  if (!url) return null;
  let blobUrl = "";
  try {
    const response = await fetch(url, { cache: "reload", signal: AbortSignal.timeout(12_000) });
    if (!response.ok) return null;
    blobUrl = URL.createObjectURL(await response.blob());
    const image = new Image();
    image.src = blobUrl;
    await image.decode();
    return image;
  } catch {
    return null;
  } finally {
    // Декодована картинка лишається в пам'яті й без адреси
    if (blobUrl) setTimeout(() => URL.revokeObjectURL(blobUrl), 30_000);
  }
}

/** Найвиразніший колір обкладинки: ним підсвічуємо фон. */
export function mainColor(image: HTMLImageElement | null, fallback: string): string {
  if (!image) return fallback;
  const small = document.createElement("canvas");
  small.width = small.height = 12;
  const c = small.getContext("2d", { willReadFrequently: true })!;
  c.drawImage(image, 0, 0, 12, 12);
  const { data } = c.getImageData(0, 0, 12, 12);
  let best = [120, 90, 75], bestScore = -1;
  for (let i = 0; i < data.length; i += 4) {
    const rgb = [data[i], data[i + 1], data[i + 2]];
    const max = Math.max(...rgb), min = Math.min(...rgb);
    const score = (max - min) * (max > 50 ? 1 : 0.3);
    if (score > bestScore) { best = rgb; bestScore = score; }
  }
  const lift = Math.max(1, 190 / Math.max(...best, 1)); // темні обкладинки теж мають світитися
  return `rgb(${best.map((v) => Math.min(255, Math.round(v * lift))).join(" ")})`;
}

const alpha = (color: string, a: number) => `color-mix(in srgb, ${color} ${Math.round(a * 100)}%, transparent)`;

export function cover(c: CanvasRenderingContext2D, image: HTMLImageElement, x: number, y: number, size: number) {
  const side = Math.min(image.naturalWidth, image.naturalHeight);
  c.drawImage(image, (image.naturalWidth - side) / 2, (image.naturalHeight - side) / 2, side, side, x, y, size, size);
}

export function text(c: CanvasRenderingContext2D, value: string, x: number, y: number, size: number, color: string, weight: number, max = Infinity) {
  c.font = `${weight} ${size}px ${FONT}`;
  c.fillStyle = color;
  let line = value;
  if (c.measureText(line).width > max) {
    const chars = [...value];
    while (chars.length && c.measureText(`${chars.join("").trimEnd()}…`).width > max) chars.pop();
    line = `${chars.join("").trimEnd()}…`;
  }
  c.fillText(line, x, y);
}

/** Темне тло, підсвічене трьома кольорами обкладинок. */
export function backdrop(c: CanvasRenderingContext2D, colors: string[]) {
  c.fillStyle = GROUND;
  c.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);
  const glow = (x: number, y: number, r: number, color: string, a: number) => {
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, alpha(color, a));
    g.addColorStop(1, alpha(color, 0));
    c.fillStyle = g;
    c.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);
  };
  glow(150, 200, 1100, colors[0], 0.6);
  glow(1050, 900, 1000, colors[1 % colors.length], 0.45);
  glow(200, 1750, 900, colors[2 % colors.length], 0.35);
  c.fillStyle = "rgb(16 14 13 / 0.28)";
  c.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);
}

/** Зберігає намальоване як PNG; false — браузер не віддав картинки. */
export async function saveCanvas(canvas: HTMLCanvasElement, name: string) {
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
  if (!blob) return false;
  const url = URL.createObjectURL(blob);
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return true;
}

/** Найменший квадрат, що закриває видиму частину сектора (середину ховає наклейка). */
function sectorBox(middle: number, step: number, r: number) {
  const xs: number[] = [], ys: number[] = [];
  for (let i = 0; i <= 48; i++) {
    const angle = middle - step / 2 + (step * i) / 48;
    for (const radius of [150, r + 2]) { xs.push(Math.cos(angle) * radius); ys.push(Math.sin(angle) * radius); }
  }
  const left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys);
  const size = Math.max(right - left, bottom - top) + 4;
  return { x: (left + right - size) / 2, y: (top + bottom - size) / 2, size };
}

function drawDisc(c: CanvasRenderingContext2D, items: CardItem[], images: (HTMLImageElement | null)[], avatar: HTMLImageElement | null, name: string) {
  const { x, y, r } = DISC;
  c.save();
  c.shadowColor = "rgb(0 0 0 / 0.75)";
  c.shadowBlur = 70;
  c.shadowOffsetY = 30;
  c.fillStyle = "#080706";
  c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill();
  c.restore();

  // Кожна обкладинка — сектор платівки; перше місце вгорі
  const step = TAU / items.length;
  const face = r - 16;
  items.forEach((item, i) => {
    const middle = -Math.PI / 2 + i * step;
    c.save();
    c.beginPath();
    if (items.length === 1) c.arc(x, y, face, 0, TAU);
    else { c.moveTo(x, y); c.arc(x, y, face, middle - step / 2, middle + step / 2); c.closePath(); }
    c.clip();
    c.fillStyle = item.color;
    c.fillRect(x - r, y - r, 2 * r, 2 * r);
    const image = images[i];
    if (image) {
      const box = sectorBox(middle, step, face);
      cover(c, image, x + box.x, y + box.y, box.size);
    }
    c.restore();
  });
  if (items.length > 1) {
    c.strokeStyle = "#080706";
    c.lineWidth = 7;
    items.forEach((_, i) => {
      const edge = -Math.PI / 2 + (i + 0.5) * step;
      c.beginPath(); c.moveTo(x, y); c.lineTo(x + Math.cos(edge) * r, y + Math.sin(edge) * r); c.stroke();
    });
  }

  // Доріжки й відблиск
  for (let g = 170; g < face; g += 7) {
    c.strokeStyle = g % 5 === 0 ? "rgb(0 0 0 / 0.42)" : "rgb(0 0 0 / 0.2)";
    c.lineWidth = g % 5 === 0 ? 2.5 : 1.5;
    c.beginPath(); c.arc(x, y, g, 0, TAU); c.stroke();
  }
  const shine = c.createConicGradient(-0.5, x, y);
  for (const [at, a] of [[0, 0], [0.06, 0.2], [0.12, 0], [0.5, 0], [0.56, 0.16], [0.62, 0], [1, 0]]) shine.addColorStop(at, `rgb(255 255 255 / ${a})`);
  c.fillStyle = shine;
  c.beginPath(); c.arc(x, y, face, 0, TAU); c.fill();

  // Наклейка з аватаркою
  c.fillStyle = "#080706";
  c.beginPath(); c.arc(x, y, 160, 0, TAU); c.fill();
  c.fillStyle = ACCENT;
  c.beginPath(); c.arc(x, y, 148, 0, TAU); c.fill();
  c.save();
  c.beginPath(); c.arc(x, y, 112, 0, TAU); c.clip();
  c.fillStyle = GROUND;
  c.fillRect(x - 112, y - 112, 224, 224);
  if (avatar) cover(c, avatar, x - 112, y - 112, 224);
  else {
    c.textAlign = "center";
    text(c, [...name][0]?.toUpperCase() ?? "", x, y + 40, 116, INK, 600);
    c.textAlign = "left";
  }
  c.restore();

  // Місця на краю платівки
  if (items.length > 1) {
    c.textAlign = "center";
    items.forEach((_, i) => {
      const middle = -Math.PI / 2 + i * step;
      const nx = x + Math.cos(middle) * (r - 62), ny = y + Math.sin(middle) * (r - 62);
      c.fillStyle = i === 0 ? ACCENT : "rgb(16 14 13 / 0.88)";
      c.beginPath(); c.arc(nx, ny, 34, 0, TAU); c.fill();
      text(c, String(i + 1), nx, ny + 14, 40, i === 0 ? GROUND : INK, 700);
    });
    c.textAlign = "left";
  }
}

function drawSide(c: CanvasRenderingContext2D, title: string, items: CardItem[], images: (HTMLImageElement | null)[] | null, x: number, width: number) {
  const top = 1300;
  text(c, title, x, top, 30, ACCENT, 600, width);
  items.forEach((item, i) => {
    const y = top + 38 + i * 98;
    const left = x + 92;
    if (images) {
      c.save();
      c.beginPath(); c.roundRect(x, y, 72, 72, 8); c.clip();
      c.fillStyle = item.color;
      c.fillRect(x, y, 72, 72);
      if (images[i]) cover(c, images[i], x, y, 72);
      c.restore();
    } else {
      text(c, String(i + 1), x + 8, y + 56, 60, i === 0 ? INK : INK_3, 700);
    }
    text(c, item.title, left, y + 32, 31, INK, 600, width - 92);
    text(c, item.artist, left, y + 66, 25, INK_2, 400, width - 92);
  });
}

export async function drawTopCard(canvas: HTMLCanvasElement, card: CardData, cancelled: () => boolean = () => false) {
  const [avatar, albums, songs] = await Promise.all([
    load(card.avatarUrl), Promise.all(card.albums.map((a) => load(a.coverUrl))), Promise.all(card.songs.map((s) => load(s.coverUrl))),
    document.fonts.load(`600 40px ${FONT}`, "Топ top"),
  ]);
  if (cancelled()) return;
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const c = canvas.getContext("2d")!;
  const [discItems, discImages] = card.albums.length ? [card.albums, albums] : [card.songs, songs];

  backdrop(c, discItems.map((item, i) => mainColor(discImages[i], item.color)));

  text(c, card.name, PAD, 140, 84, INK, 700, 660);
  text(c, `@${card.username}`, PAD, 190, 32, INK_2, 400, 660);
  c.textAlign = "right";
  text(c, "Топ 5", CARD_WIDTH - PAD, 140, 84, ACCENT, 700);
  text(c, String(new Date().getFullYear()), CARD_WIDTH - PAD, 190, 32, INK_2, 400);
  c.textAlign = "left";

  drawDisc(c, discItems, discImages, avatar, card.name);

  const both = card.albums.length > 0 && card.songs.length > 0;
  const width = both ? 444 : CARD_WIDTH - 2 * PAD;
  if (card.albums.length) drawSide(c, "Альбоми", card.albums, null, PAD, width);
  if (card.songs.length) drawSide(c, "Пісні", card.songs, songs, both ? CARD_WIDTH - PAD - width : PAD, width);
  text(c, "MusicMind", PAD, CARD_HEIGHT - 40, 26, INK_3, 600);
}
