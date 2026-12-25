"""Comparable forms of artist names and album titles."""

import re
import unicodedata

LATIN = re.compile(r"[a-z]")
# the official Ukrainian romanisation, so "Океан Ельзи" and "Okean Elzy" are the same name
UKRAINIAN = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ie", "ж": "zh", "з": "z", "и": "y",
    "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "iu",
    "я": "ia", "ё": "e", "ы": "y", "э": "e", "ъ": ""})


def plain_name(name: str) -> str:
    """Undoes the decorative letter of "KoЯn"; other names stay as they are."""
    if LATIN.search(name.casefold()):
        return name.replace("Я", "r").replace("я", "r")
    return name


def name_key(name: str) -> str:
    """Letters and digits only, romanised: "KoЯn" is "Korn" and any crosses fit "✝✝✝ (Crosses)"."""
    folded = plain_name(name).casefold().translate(UKRAINIAN)
    plain = unicodedata.normalize("NFKD", folded)
    return "".join(c for c in plain if c.isalnum()) or folded
