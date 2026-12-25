"""Formulas (2.1)-(2.8) on examples computed by hand."""

from math import log, sqrt

import pytest

from app.services import math_model as mm


def test_weighted_rating_2_1():
    # v=5, m=5: half own average, half global
    assert mm.weighted_rating(5.0, 5, 3.0) == pytest.approx(4.0)
    assert mm.weighted_rating(0, 0, 3.2) == 3.2


def test_personal_weight_2_2():
    assert mm.personal_weight(4.5, 3.25, 0, 0) == pytest.approx(0.5)
    assert mm.personal_weight(None, 3.0, 10, 10) == pytest.approx(0.5)


def test_taste_vector_2_3():
    vector = mm.taste_vector({"a": 5, "b": 3}, {}, {"a": [("rock", 100)], "b": [("rock", 50), ("pop", 100)]})
    assert vector == pytest.approx({"rock": 0.4 - 0.2, "pop": -0.4})


def test_diversity_2_4():
    assert mm.diversity({"a": 1, "b": 1, "c": -5}) == pytest.approx(1.0)
    assert mm.diversity({"a": 3, "b": 1}) == pytest.approx(-(0.75 * log(0.75) + 0.25 * log(0.25)) / log(2))
    assert mm.diversity({"a": 1}) == 0


def test_mainstream_2_5():
    assert mm.mainstream([1000, 100_000], 1000, 100_000) == pytest.approx(0.5)


def test_compatibility_2_6():
    few = mm.compatibility({"a": 1}, {"a": 1, "b": 1}, {}, {})
    assert few["score"] == pytest.approx(1 / sqrt(2))
    scores = {str(i): i for i in range(1, 6)}
    full = mm.compatibility({"a": 1}, {"a": 1}, scores, scores)
    assert full["pearson"] == pytest.approx(1.0) and full["score"] == pytest.approx(1.0)


def test_recommendation_parts_2_7():
    rarity = mm.tag_rarity({"a": [("rock", 100)], "b": [("rock", 100), ("doom", 100)], "c": []})
    assert rarity == pytest.approx({"rock": log(2), "doom": log(3)})
    # the rare genre outweighs the common one
    taste = {"rock": 1.0, "doom": 1.0}
    doom = mm.genre_similarity(taste, [("doom", 100)], rarity)
    assert doom == pytest.approx(log(3) / sqrt(log(2) ** 2 + log(3) ** 2))
    assert doom > mm.genre_similarity(taste, [("rock", 100)], rarity)
    # 1 - (1 - 0.8 * 1) * (1 - 0.5 * 0.5)
    assert mm.artist_similarity({"x": 0.8, "y": 0.5}, {"x": 4, "y": 2}) == pytest.approx(0.85)
    assert mm.artist_similarity({"y": 0.5}, {"x": 4, "y": 2}) == pytest.approx(0.25)
    assert mm.artist_similarity({}, {}) == 0


def test_recommendation_2_7():
    assert mm.recommendation_score(1.0, 0.5, 4.0) == pytest.approx(0.5 + 0.15 + 0.16)


def test_album_score_2_8():
    assert mm.album_score(4, 0, 12, 0) == 4  # no songs rated: nothing changes
    assert mm.album_score(4, 0, 0, 0) == 4  # the track list is unknown
    assert mm.album_score(4, 3, 12, 5) == pytest.approx(4.125)  # a quarter of the songs: 1/8 of the way
    assert mm.album_score(4, 12, 12, 2) == pytest.approx(3)  # all songs: half and half
    assert 0.5 <= mm.album_score(0.5, 1, 1, 5) <= 5
