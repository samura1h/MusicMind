// Картки «Підсумки року»: той самий розмір і ті самі засоби, що в картки «Топ 5».

import { ACCENT, CARD_HEIGHT, CARD_WIDTH, FONT, GROUND, INK, INK_2, INK_3, PAD, backdrop, cover, load, mainColor, text } from "./topCard";

export interface YearCardData {
  year: number; username: string;
  title: string; // «Альбом року»
  main: string;
  sub: string;
  coverUrls: (string | null)[]; // перша — велика
  round?: boolean; // фото артиста
  figure?: string; // велике число замість обкладинки
  rows: { title: string; value: string }[];
}

/** Перенос слів; останній рядок скорочує text(). */
function lines(c: CanvasRenderingContext2D, value: string, size: number, width: number, limit: number) {
  c.font = `700 ${size}px ${FONT}`;
  const out: string[] = [];
  for (const word of value.split(/\s+/)) {
    const last = out.at(-1);
    if (last !== undefined && (c.measureText(`${last} ${word}`).width <= width || out.length === limit)) out[out.length - 1] = `${last} ${word}`;
    else out.push(word);
  }
  return out;
}

export async function drawYearCard(canvas: HTMLCanvasElement, card: YearCardData, cancelled: () => boolean = () => false) {
  const [images] = await Promise.all([Promise.all(card.coverUrls.slice(0, 5).map(load)), document.fonts.load(`700 40px ${FONT}`, "Рік year")]);
  if (cancelled()) return;
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const c = canvas.getContext("2d")!;
  const color = (i: number) => mainColor(images[i] ?? images[0] ?? null, "#7a4a35");
  backdrop(c, [color(0), color(1), color(2)]);

  const width = CARD_WIDTH - 2 * PAD;
  text(c, card.title, PAD, 150, 72, INK, 700, width - 230);
  c.textAlign = "right";
  text(c, String(card.year), CARD_WIDTH - PAD, 150, 72, ACCENT, 700);
  c.textAlign = "left";
  text(c, `@${card.username}`, PAD, 204, 32, INK_2, 400, width);

  const size = 860, x = (CARD_WIDTH - size) / 2, y = 270;
  if (card.figure) {
    c.textAlign = "center";
    text(c, card.figure, CARD_WIDTH / 2, y + 560, 400, INK, 700, width);
    c.textAlign = "left";
  } else {
    c.save();
    c.shadowColor = "rgb(0 0 0 / 0.7)"; c.shadowBlur = 70; c.shadowOffsetY = 30;
    c.fillStyle = "#24201E";
    c.beginPath();
    if (card.round) c.arc(CARD_WIDTH / 2, y + size / 2, size / 2, 0, Math.PI * 2); else c.roundRect(x, y, size, size, 16);
    c.fill();
    c.restore();
    c.save();
    c.clip();
    if (images[0]) cover(c, images[0], x, y, size);
    else {
      c.textAlign = "center";
      text(c, [...card.main][0]?.toUpperCase() ?? "", CARD_WIDTH / 2, y + size / 2 + 110, 320, INK_3, 700);
      c.textAlign = "left";
    }
    c.restore();
  }

  let at = y + size + 110;
  for (const line of lines(c, card.main, 76, width, 2)) { text(c, line, PAD, at, 76, INK, 700, width); at += 84; }
  text(c, card.sub, PAD, at - 14, 36, INK_2, 400, width);
  at = Math.max(at + 70, 1520);
  card.rows.slice(0, 4).forEach((row, i) => {
    const line = at + i * 66;
    c.textAlign = "right";
    text(c, row.value, CARD_WIDTH - PAD, line, 34, INK_2, 600);
    c.textAlign = "left";
    text(c, row.title, PAD, line, 34, INK, 500, width - 300);
  });
  c.fillStyle = GROUND;
  text(c, "MusicMind", PAD, CARD_HEIGHT - 40, 26, INK_3, 600);
}
