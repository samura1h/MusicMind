const SIDE = 512;

/** Вирізає з фото квадрат по центру й зменшує його, тож розмір файлу з телефона не важливий. */
export async function squarePhoto(file: File): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => {
    throw new Error("Не вдалося відкрити фото. Спробуйте JPG, PNG або WebP");
  });
  const side = Math.min(image.width, image.height);
  const canvas = Object.assign(document.createElement("canvas"), { width: SIDE, height: SIDE });
  const context = canvas.getContext("2d")!;
  context.imageSmoothingQuality = "high";
  context.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, SIDE, SIDE);
  image.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Не вдалося обробити фото"))), "image/webp", 0.9));
}
