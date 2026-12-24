import math
import random

import numpy as np
import pytest
import yaml

from thali.city import City, _connected, hot_minutes, in_gurugram, ride_limit, settings, temperature, to_degrees, to_metres


def small(roads: list[tuple[int, int, float]], n: int) -> City:
    out = [[] for _ in range(n)]
    for a, b, m in roads:
        out[a].append((b, m))
    return City(np.arange(n) * 100.0, np.zeros(n), out, np.ones(n, dtype=bool), {}, np.arange(n))


def test_food_cools_as_newton_says():
    food = {"packed_at": 80, "outside": 20, "served_at": 50, "cooling": 0.05}
    assert temperature(0, food) == 80
    assert hot_minutes(food) == pytest.approx(math.log(2) / 0.05)
    assert temperature(hot_minutes(food), food) == pytest.approx(50)


def test_a_colder_day_leaves_less_time(cfg):
    cold = {**cfg, "food": {**cfg["food"], "outside": 5}}
    assert ride_limit(cold) < ride_limit(cfg)


def test_one_way_streets_are_kept():
    c = small([(0, 1, 2), (1, 2, 2), (2, 0, 9)], 3)
    assert c.ride(0, 99) == {0: 0, 1: 2, 2: 4}
    assert c.ride(2, 99) == {2: 0, 0: 9, 1: 11}


def test_a_ride_stops_at_the_limit():
    c = small([(0, 1, 2), (1, 2, 2)], 3)
    assert c.ride(0, 3.9) == {0: 0, 1: 2}


def test_rides_match_a_slower_method():
    """Bellman-Ford shares no code with the heap, and must agree on random networks."""
    rnd = random.Random(4)
    for _ in range(20):
        n = 25
        roads = [(rnd.randrange(n), rnd.randrange(n), rnd.uniform(0.1, 5)) for _ in range(70)]
        best = [math.inf] * n
        best[0] = 0
        for _ in range(n):
            for a, b, m in roads:
                best[b] = min(best[b], best[a] + m)
        got = small(roads, n).ride(0, 1e9)
        assert [got.get(i, math.inf) for i in range(n)] == pytest.approx(best)


def test_dead_ends_and_islands_are_left_out():
    out = [[(1, 1)], [(2, 1)], [(0, 1), (3, 1)], [], [(5, 1)], [(4, 1)]]
    back = [[] for _ in out]
    for a, to in enumerate(out):
        for b, m in to:
            back[b].append((a, m))
    assert _connected(out, back).tolist() == [True, True, True, False, False, False]


def test_places_survive_the_change_of_units():
    lat, lon = to_degrees(*to_metres(28.46, 77.05))
    assert (lat, lon) == pytest.approx((28.46, 77.05), abs=2e-5)


def test_delhi_is_left_out():
    n = 20
    b = {"gx": np.arange(n), "gy": np.zeros(n, int), "gurugram": np.where(np.arange(n) < 10, 5, 0), "delhi": np.where(np.arange(n) < 10, 0, 5)}
    inside = in_gurugram(b)
    assert inside[:8].all() and not inside[12:].any()


def test_the_border_does_not_depend_on_the_order_of_the_blocks(city):
    """On a grid many blocks are equally near, and picking only some of them gave different answers on different computers."""
    keys = ("gx", "gy", "gurugram", "delhi")
    mix = np.random.default_rng(7).permutation(len(city.blocks["gx"]))
    assert (in_gurugram({k: city.blocks[k][mix] for k in keys}) == in_gurugram(city.blocks)[mix]).all()


@pytest.mark.parametrize(
    ("part", "key", "value"),
    [("food", "served_at", 90), ("food", "cooling", 0), ("scooter", "trunk", 0), ("demand", "homes", 0.9), ("sites", "days", 5), ("food", "after_ride", 30)],
)
def test_bad_settings_are_refused(tmp_path, cfg, part, key, value):
    bad = {**cfg, part: {**cfg[part], key: value}}
    (tmp_path / "config.yml").write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        settings(tmp_path)


def test_the_real_city_is_connected(city):
    assert len(city.x) == 87_386
    assert city.main.mean() > 0.8
    assert (city.block_node >= 0).mean() > 0.95
