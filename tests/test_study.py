import itertools

import numpy as np
import pytest

from thali.study import circles, demand, network, pick, reach, shortest_round


def test_shares_add_up_and_ignore_delhi():
    b = {"low": np.array([100, 0, 50]), "towers": np.array([0, 100, 0]), "offices": np.array([1, 3, 9])}
    h, o, both = demand(b, np.array([True, True, False]), 0.7, 3, 6)
    assert h.tolist() == pytest.approx([1 / 3, 2 / 3, 0])
    assert o.tolist() == [0.25, 0.75, 0]
    assert both.sum() == pytest.approx(1)


def test_neighbours_do_not_both_make_the_list():
    sites = [{"x": 0, "y": 0}, {"x": 100, "y": 0}, {"x": 5000, "y": 0}]
    assert pick(np.array([0.9, 0.8, 0.1]), sites, {"sites": {"apart": 900, "shortlist": 2}}) == [0, 2]


def test_the_network_swaps_its_first_choice_when_that_helps():
    # Site 0 is the best alone, but 1 and 2 together cover everything.
    hot = np.array([[1, 1, 1, 0, 0, 1], [1, 1, 0, 1, 0, 0], [0, 0, 1, 0, 1, 1]], dtype=bool)
    w = np.full(6, 1 / 6)
    assert network(hot, w, 1) == [0]
    assert sorted(network(hot, w, 2)) == [1, 2]


def test_the_visiting_order_is_the_quickest():
    rnd = np.random.default_rng(2)
    for _ in range(10):
        m = rnd.uniform(1, 9, (6, 6))
        cost = lambda o, m=m: sum(m[a, b] for a, b in itertools.pairwise(o))  # noqa: E731
        order = shortest_round(m)
        assert sorted(order) == list(range(6))
        assert cost(order) == pytest.approx(min(cost(o) for o in itertools.permutations(range(6))))


def test_sharing_the_rides_between_cores_changes_nothing(city, found):
    some = [s["node"] for s in found["sites"]][::60]
    assert np.array_equal(reach(city, some, 13.0), np.array([r for r in reach(city, some * 20, 13.0)[: len(some)]]))


def test_every_check_passes(found):
    assert found["problems"] and not any(found["problems"].values())


def test_the_real_network_is_close_to_the_best_pair(found):
    """Every pair of the 340 sites is tried, so the two-kitchen answer is compared with the true best."""
    hot = found["minutes"] <= found["ride_limit"]
    alone = hot @ found["both"]
    shared = (hot * found["both"]) @ hot.T.astype(float)
    best = (alone[:, None] + alone[None, :] - shared).max()
    assert found["networks"][1]["both"] >= 0.98 * best


def test_reach_beats_the_busiest_markets(found):
    assert all(n["both"] > n["busiest"] for n in found["networks"])


def test_most_of_the_list_survives_every_change_of_assumption(found):
    assert found["trials"] == 27
    assert sum(s["steady"] == 27 for s in found["shortlist"]) >= 6
    assert min(s["steady"] for s in found["shortlist"]) >= 9


def test_a_circle_promises_too_much(found):
    c = found["circle"]
    assert c["guess"] > c["real"]
    assert 0.05 < c["cold"] < 0.4
    assert circles.__doc__
