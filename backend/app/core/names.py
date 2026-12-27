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


# "Live Through This" and "Live Forever" are studio albums, so the word alone is not enough
CONCERT = re.compile(
    r"\blive\W*(at|from|around|sessions?|tour|album|version|recordings?|shit|sh\Wt|(&|and) (acoustic|loud|rare))\b"
    r"|^live (in|on)\b|^live\W*:|[(\[–—-][^)\]]*\blive\b|(?<!to )(?<!long )(?<!we )(?<!i )\blive\W*$"
    r"|\bunplugged\b|\bin concert\b|\bнаживо\b|^\d{4}[.-]\d{2}[.-]\d{2}", re.I)


def is_live(title: str) -> bool:
    """A concert recording, as far as the title tells."""
    return bool(CONCERT.search(title))


COLLECTION = re.compile(r"\b(greatest hits|best of|the best|the essential|anthology)\b", re.I)


def is_collection(title: str) -> bool:
    """Songs of other albums put together. Deezer often calls such a record an album."""
    return bool(COLLECTION.search(title))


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
