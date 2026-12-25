// Файли з «Завантажити дані» Spotify. Читаємо їх у браузері: на сервер ідуть лише назви, час і тривалість,
// а не IP-адреси та пристрої, які теж є у повній історії.

export interface HistoryPlay { artist: string; track: string; album: string | null; at: string; ms: number }

const MIN_MS = 30_000; // коротше — пропущений трек

export function parseHistory(json: unknown): HistoryPlay[] {
  if (!Array.isArray(json)) return [];
  return json.flatMap((row: Record<string, unknown> | null): HistoryPlay[] => {
    if (!row || typeof row !== "object") return [];
    const full = "ts" in row; // повна історія; інакше коротка, за останній рік
    const artist = full ? row.master_metadata_album_artist_name : row.artistName;
    const track = full ? row.master_metadata_track_name : row.trackName;
    const album = full ? row.master_metadata_album_album_name : null;
    const ms = full ? row.ms_played : row.msPlayed;
    const time = new Date(full ? String(row.ts) : `${String(row.endTime).replace(" ", "T")}:00Z`);
    if (typeof artist !== "string" || typeof track !== "string" || !artist.trim() || !track.trim()) return []; // подкасти
    if (typeof ms !== "number" || ms < MIN_MS || Number.isNaN(time.getTime())) return [];
    return [{ artist, track, album: typeof album === "string" ? album : null, at: time.toISOString(), ms: Math.min(Math.round(ms), 86_400_000) }];
  });
}
