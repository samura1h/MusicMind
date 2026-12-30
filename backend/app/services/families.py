"""Groups of genres: "nu metal" and "thrash metal" are metal. The same list as in frontend/src/lib/genreFamily.ts.

The order matters: "rap metal" is metal, "hardcore hip hop" is hip hop, "pop rock" is rock, "dream pop" is indie.
"""

import re
from collections import Counter
from collections.abc import Iterable

FAMILIES = (
    ("Метал", re.compile(r"metal|thrash|grind|gorenoise")),
    ("Хіп-хоп", re.compile(r"hip.?hop|gangsta|g-funk|jazz rap|conscious|boom bap|\brap$|^trap$|grime|drill")),
    ("Інді", re.compile(r"indie|shoegaze|dream pop|jangle|lo-fi")),
    ("Панк", re.compile(r"punk|hardcore|emo|screamo")),
    ("Рок", re.compile(r"rock|rapcore|grunge|britpop|^alternative$|glam|new wave")),
    ("K-pop", re.compile(r"k-pop")),
    ("Електронна", re.compile(r"electronic|techno|house|ambient|idm|trip hop|downtempo|"
                              r"dubstep|garage|industrial|trance|edm|^dance$")),
    ("R&B і соул", re.compile(r"r&b|soul|funk|disco|go-go")),
    ("Джаз", re.compile(r"jazz|bebop|swing")),
    ("Класична", re.compile(r"classical|orchestral|baroque$")),
    ("Фолк", re.compile(r"folk|singer-songwriter")),
    ("Блюз", re.compile(r"blues")),
    ("Реггі", re.compile(r"reggae|ska$|dub$")),
    ("Кантрі", re.compile(r"country|americana")),
    ("Поп", re.compile(r"pop|adult contemporary")),
)


def family_of(tag: str) -> str | None:
    return next((name for name, pattern in FAMILIES if pattern.search(tag)), None)


def main_family(tags: Iterable[tuple[str, int]]) -> str | None:
    """The heaviest group among the (genre, weight) pairs of an album or an artist."""
    weights: Counter = Counter()
    for tag, weight in tags:
        if family := family_of(tag):
            weights[family] += weight
    return max(weights, key=weights.get, default=None)
