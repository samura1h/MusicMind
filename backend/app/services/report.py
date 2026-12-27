"""Report forms: "My music year" as PDF and CSV."""

import csv
import io
from pathlib import Path

from fpdf import FPDF

FONTS = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]


def to_csv(stats: dict) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Альбом", "Артист", "Рік", "Оцінка", "Дата оцінки"])
    for row in stats["ratings"]:
        cells = [row["title"], row["artist"], row["year"] or "", str(row["score"]).replace(".", ","), row["date"]]
        # a leading =,+,-,@ would be executed as a formula by spreadsheets
        writer.writerow([f"'{c}" if str(c).startswith(("=", "+", "-", "@")) else c for c in cells])
    return out.getvalue().encode("utf-8-sig")


def to_pdf(name: str, stats: dict, profile: dict) -> bytes:
    regular, bold = next(pair for pair in FONTS if Path(pair[0]).exists())
    pdf = FPDF()
    pdf.add_font("main", "", regular)
    pdf.add_font("main", "B", bold)
    pdf.add_page()

    def line(text: str, size: int = 11, style: str = "", gap: int = 6):
        pdf.set_font("main", style, size)
        pdf.multi_cell(0, gap, text, new_x="LMARGIN", new_y="NEXT")

    line(f"Мій музичний рік {stats['year']}", 20, "B", 10)
    line(name, 12)
    pdf.ln(4)
    line(f"Оцінено альбомів: {len(stats['ratings'])}")
    line(f"Середня оцінка: {stats['avgScore']:.2f}".replace(".", ","))
    line(f"Прослуховувань за рік: {stats['totalListens']}")
    line(f"Різноманітність смаку (2.4): {profile['diversity']:.2f}".replace(".", ","))
    popular = profile["mainstream"]
    line("Мейнстримність (2.5): " + ("ще немає даних" if popular is None else f"{popular:.2f}".replace(".", ",")))
    if profile["topTags"]:
        line("Улюблені жанри: " + ", ".join(tag for tag, _ in profile["topTags"][:5]))
    if profile["topArtists"]:
        line("Артисти: " + ", ".join(a["name"] for a in profile["topArtists"][:5]))
    pdf.ln(4)
    line("Найкращі альбоми року", 14, "B", 8)
    pdf.set_font("main", "", 10)
    with pdf.table(col_widths=(46, 34, 10, 10), text_align=("LEFT", "LEFT", "CENTER", "CENTER")) as table:
        table.row(["Альбом", "Артист", "Рік", "Оцінка"])
        for row in stats["ratings"][:30]:
            table.row([row["title"], row["artist"], str(row["year"] or "—"), str(row["score"]).replace(".", ",")])
    pdf.ln(4)
    line("Прослуховування за місяцями", 14, "B", 8)
    peak = max(stats["listensByMonth"]) or 1
    for month, count in zip("січ лют бер кві тра чер лип сер вер жов лис гру".split(), stats["listensByMonth"],
                            strict=True):
        pdf.set_font("main", "", 10)
        pdf.cell(14, 5, month)
        y = pdf.get_y()
        pdf.set_fill_color(255, 122, 69)
        if count:
            pdf.rect(pdf.get_x(), y + 1, 120 * count / peak, 3, style="F")
        pdf.set_x(160)
        pdf.cell(0, 5, str(count), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
