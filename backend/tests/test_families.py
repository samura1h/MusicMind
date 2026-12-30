import pytest

from app.services.families import family_of, main_family


@pytest.mark.parametrize(("tag", "family"), [
    ("rap metal", "Метал"), ("hardcore hip hop", "Хіп-хоп"), ("pop rock", "Рок"), ("dream pop", "Інді"),
    ("pop punk", "Панк"), ("electropop", "Поп"), ("trip hop", "Електронна"), ("dance-pop", "Поп"),
    ("k-pop", "K-pop"), ("r&b/soul", "R&B і соул"), ("hip-hop/rap", "Хіп-хоп"), ("seattle", None)])
def test_family_of_a_genre(tag, family):
    assert family_of(tag) == family


@pytest.mark.parametrize("tag", ["pop rap", "boom bap", "cloud rap", "trap"])
def test_rap_is_hip_hop(tag):
    assert family_of(tag) == "Хіп-хоп"


def test_heaviest_family_wins():
    assert main_family([("pop", 100), ("nu metal", 60), ("heavy metal", 60), ("seattle", 100)]) == "Метал"
    assert main_family([]) is None
