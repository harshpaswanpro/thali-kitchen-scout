"""Find markets, measure what a kitchen in each could reach, build the shortlist and try to break it."""

from __future__ import annotations

import itertools
import math
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

from .city import CELL, City, hot_minutes, in_gurugram, load, ride_limit, to_degrees

RING = 2  # blocks around a market that count as its neighbourhood


def demand(blocks: dict, here: np.ndarray, homes: float, low: float, tower: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each block's share of Gurugram's home floor space, of its office places, and of both together."""
    h = np.where(here, blocks["low"] * low + blocks["towers"] * tower, 0).astype(float)
    o = np.where(here, blocks["offices"], 0).astype(float)
    h, o = h / h.sum(), o / o.sum()
    return h, o, homes * h + (1 - homes) * o


def road_names(root: Path) -> list[tuple[float, float, str]]:
    rows = (
        duckdb.connect()
        .execute(
            f"""SELECT (m.x + n.x) / 2, (m.y + n.y) / 2, e.name FROM '{(root / "data/edges.parquet").as_posix()}' e
            JOIN '{(root / "data/nodes.parquet").as_posix()}' m ON m.node = e.a JOIN '{(root / "data/nodes.parquet").as_posix()}' n ON n.node = e.b
            WHERE e.name IS NOT NULL AND e.class IN ('trunk', 'primary', 'secondary', 'tertiary', 'residential', 'unclassified') ORDER BY 1, 2, 3"""
        )
        .fetchall()
    )
    return [
        r
        for r in rows
        if r[2].isascii()
        and len(r[2]) <= 40
        and not re.fullmatch(
            r"(?i)[\w-]{1,4}|(street|road|gali|lane|block)[ -]*(no\.?)?[ -]*\w{1,3}|sector road.*|.*(underpass|flyover|chowk|entry|exit|ramp|road to|towers|gate).*|sector [\w ]*road",
            r[2],
        )
    ]


def _spots(city: City, i: int) -> list[int]:
    """Up to four junctions of a block, one from each quarter. One doorway is not enough: a lane that is one-way can triple the ride."""
    x, y = city.blocks["gx"][i] * CELL, city.blocks["gy"][i] * CELL
    got = [city.nearest(x + CELL * a, y + CELL * b) for a in (0.25, 0.75) for b in (0.25, 0.75)]
    return sorted({n for n, gap in got if gap <= CELL} | {int(city.block_node[i])})


def find_sites(root: Path, city: City, here: np.ndarray, weight: np.ndarray, limit: float, longest: float, cfg: dict) -> tuple[list[dict], np.ndarray]:
    """Blocks in Gurugram with enough shops that a kitchen could plausibly rent one, each at the best of its spots, and the minutes from there to every block."""
    b, named = city.blocks, road_names(root)
    nx, ny = np.array([r[0] for r in named]), np.array([r[1] for r in named])
    at = {(int(x), int(y)): i for i, (x, y) in enumerate(zip(b["gx"], b["gy"], strict=True))}
    markets = np.flatnonzero((b["shops"] >= cfg["sites"]["shops"]) & here & (city.block_node >= 0))
    spots = {int(i): _spots(city, i) for i in markets}
    nodes = sorted({n for s in spots.values() for n in s})
    minutes = reach(city, nodes, longest)
    worth = dict(zip(nodes, (minutes <= limit) @ weight, strict=True))
    sites: dict[int, dict] = {}
    for i in sorted(markets, key=lambda i: -b["shops"][i]):
        node = max(spots[int(i)], key=worth.get)
        x, y = float(city.x[node]), float(city.y[node])
        around = [at[k] for dx in range(-RING, RING + 1) for dy in range(-RING, RING + 1) if (k := (int(b["gx"][i]) + dx, int(b["gy"][i]) + dy)) in at]
        d = (nx - x) ** 2 + (ny - y) ** 2
        k = int(d.argmin())
        lat, lon = to_degrees(x, y)
        site = {
            "node": node,
            "x": x,
            "y": y,
            "lat": float(lat),
            "lon": float(lon),
            "sector": f"Sector {int(b['sector'][i])}" if b["sector"][i] else "",
            "road": named[k][2] if d[k] < 400**2 else "",
            "shops": int(b["shops"][i]),
            "food": int(sum(b["food"][j] for j in around)),
            "agencies": int(sum(b["agencies"][j] for j in around)),
        }
        sites.setdefault(node, site)
    out = sorted(sites.values(), key=lambda s: (s["x"], s["y"]))
    row = {n: i for i, n in enumerate(nodes)}
    return out, minutes[[row[s["node"]] for s in out]]


_shared: list = []  # the city, once in each worker


def _begin(city: City) -> None:
    _shared[:] = [city]


def _row(node: int, limit: float) -> np.ndarray:
    city = _shared[0]
    t = city.ride(node, limit)
    return np.array([t.get(int(n), np.inf) if n >= 0 else np.inf for n in city.block_node], dtype=np.float32)


def reach(city: City, nodes: list[int], limit: float) -> np.ndarray:
    """Minutes from every junction in the list to every block, infinite when the ride is over the limit. Big lists are shared between processor cores."""
    if len(nodes) < 100:
        _begin(city)
        return np.array([_row(n, limit) for n in nodes])
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1), initializer=_begin, initargs=(city,)) as pool:
        return np.array(list(pool.map(_row, nodes, itertools.repeat(limit), chunksize=25)))


def pick(score: np.ndarray, sites: list[dict], cfg: dict) -> list[int]:
    """The best sites that are not next door to a better one."""
    chosen: list[int] = []
    for i in np.argsort(-score, kind="stable"):
        s = sites[i]
        if all(math.hypot(s["x"] - sites[j]["x"], s["y"] - sites[j]["y"]) >= cfg["sites"]["apart"] for j in chosen):
            chosen.append(int(i))
            if len(chosen) == cfg["sites"]["shortlist"]:
                break
    return chosen


def network(hot: np.ndarray, weight: np.ndarray, size: int) -> list[int]:
    """The kitchens that together reach the most: add the best next one, then swap while a swap still helps."""
    chosen: list[int] = []
    for _ in range(size):
        covered = hot[chosen].any(axis=0)
        chosen.append(int((hot @ (weight * ~covered)).argmax()))
        better = True
        while better:
            better = False
            for k in range(len(chosen)):
                rest = hot[chosen[:k] + chosen[k + 1 :]].any(axis=0)
                gain = hot @ (weight * ~rest)
                if gain.max() > gain[chosen[k]] + 1e-9:
                    chosen[k], better = int(gain.argmax()), True
    return chosen


def circles(city: City, sites: list[dict], hot: np.ndarray, weight: np.ndarray, score: np.ndarray) -> dict:
    """What a circle on a map would have said: same average reach, but no roads, railway or one-way streets."""
    bx, by = (city.blocks["gx"] + 0.5) * CELL, (city.blocks["gy"] + 0.5) * CELL
    far = np.array([np.hypot(bx - s["x"], by - s["y"]) for s in sites])
    low, high = 500.0, 12_000.0
    for _ in range(40):  # the radius that gives the same average reach as the roads
        mid = (low + high) / 2
        low, high = (mid, high) if ((far <= mid) @ weight).mean() < score.mean() else (low, mid)
    flat = far <= low
    guess = flat @ weight
    worst = int((guess - score).argmax())
    promised = (flat @ weight).sum()
    return {"radius": low, "cold": float(((flat & ~hot) @ weight).sum() / promised), "worst": worst, "guess": float(guess[worst]), "real": float(score[worst])}


def shortest_round(minutes: np.ndarray) -> list[int]:
    """The quickest order to visit every stop once, starting anywhere (Held-Karp, exact)."""
    n = len(minutes)
    best = {(1 << i, i): (0.0, -1) for i in range(n)}
    for size in range(2, n + 1):
        for some in itertools.combinations(range(n), size):
            bits = sum(1 << i for i in some)
            for j in some:
                rest = bits ^ (1 << j)
                best[bits, j] = min((best[rest, k][0] + minutes[k, j], k) for k in some if k != j)
    bits, at = (1 << n) - 1, min(range(n), key=lambda j: best[(1 << n) - 1, j][0])
    order = []
    while at >= 0:
        order.append(at)
        bits, at = bits ^ (1 << at), best[bits, at][1]
    return order[::-1]


def run(root: Path, cfg: dict) -> dict:
    city = load(root, cfg)
    here = in_gurugram(city.blocks)
    limit, d = ride_limit(cfg), cfg["demand"]
    homes, offices, both = demand(city.blocks, here, d["homes"], d["low_floors"], d["tower_floors"])
    sites, minutes = find_sites(root, city, here, both, limit, limit * max(1, *cfg["stress"]["speed"]), cfg)
    hot = minutes <= limit
    score = hot @ both
    short = pick(score, sites, cfg)

    trials = list(itertools.product(cfg["stress"]["speed"], cfg["stress"]["tower_floors"], cfg["stress"]["homes"]))
    times_in = np.zeros(len(sites), int)
    for speed, tower, share in trials:
        s = (minutes <= limit * speed) @ demand(city.blocks, here, share, d["low_floors"], tower)[2]
        chosen = pick(s, sites, cfg)
        for i in short:  # a site next door to a chosen one still counts, because the visit is the same
            times_in[i] += any(math.hypot(sites[i]["x"] - sites[j]["x"], sites[i]["y"] - sites[j]["y"]) < cfg["sites"]["apart"] for j in chosen)

    nets = []
    for k in range(1, cfg["sites"]["kitchens"] + 1):
        chosen = network(hot, both, k)
        near = minutes[chosen].min(axis=0)
        got = near <= limit
        crowd = hot[pick(np.array([s["shops"] for s in sites]), sites, cfg)[:k]].any(axis=0)
        nets.append({"sites": chosen, "homes": float(homes[got].sum()), "offices": float(offices[got].sum()), "both": float(both[got].sum()), "busiest": float(both[crowd].sum())})

    legs = np.array([[city_ride.get(sites[j]["node"], np.inf) for j in short] for city_ride in (city.ride(sites[i]["node"], 120) for i in short)])
    legs = (legs + legs.T) / 2  # one-way streets make the two directions differ a little
    order = shortest_round(legs)
    per = len(short) // cfg["sites"]["days"]
    rows = []
    for rank, i in enumerate(short, 1):
        t = minutes[i]
        ok = t <= limit
        stop = order.index(rank - 1)
        rows.append(
            {
                **sites[i],
                "site": i,
                "rank": rank,
                "score": float(score[i]),
                "homes": float(homes[ok].sum()),
                "offices": float(offices[ok].sum()),
                "steady": int(times_in[i]),
                "day": stop // per + 1,
                "stop": stop % per + 1,
            }
        )
    return {
        "city": city,
        "here": here,
        "homes": homes,
        "offices": offices,
        "both": both,
        "sites": sites,
        "score": score,
        "minutes": minutes,
        "shortlist": rows,
        "networks": nets,
        "trials": len(trials),
        "circle": circles(city, sites, hot, both, score),
        "ride_limit": limit,
        "hot_minutes": hot_minutes(cfg["food"]),
        "visit_minutes": float(sum(legs[a, b] for a, b in itertools.pairwise(order))),
        "listed_minutes": float(sum(legs[a, b] for a, b in itertools.pairwise(range(len(short))))),
        "typical": float(np.median(score)),
        "cell": CELL,
    }
