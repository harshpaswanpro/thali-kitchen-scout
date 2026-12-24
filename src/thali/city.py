"""The road graph, the blocks and how long hot food may travel."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import yaml

CENTRE = (77.045, 28.445)
CELL = 250
METRES_X = 111320 * math.cos(math.radians(CENTRE[1]))


def settings(root: Path) -> dict:
    cfg = yaml.safe_load((root / "config.yml").read_text(encoding="utf-8"))
    f, d, s = cfg["food"], cfg["demand"], cfg["sites"]
    if not f["packed_at"] > f["served_at"] > f["outside"] or not 0 < f["cooling"] < 1:
        raise ValueError("food: temperatures must fall from packed_at to served_at to outside, and cooling must be between 0 and 1")
    if min(cfg["scooter"].values()) <= 0:
        raise ValueError("scooter: every speed must be above zero")
    if abs(d["homes"] + d["offices"] - 1) > 1e-9:
        raise ValueError("demand: homes and offices must add up to 1")
    if s["shortlist"] % s["days"] or s["shortlist"] > 14:
        raise ValueError("sites: the shortlist must divide evenly into the visiting days and hold at most 14 sites")
    if ride_limit(cfg) <= 1:
        raise ValueError("food: nothing arrives hot with these numbers")
    return cfg


def temperature(minutes: float, food: dict) -> float:
    """Newton's law of cooling."""
    return food["outside"] + (food["packed_at"] - food["outside"]) * math.exp(-food["cooling"] * minutes)


def hot_minutes(food: dict) -> float:
    """Minutes from packing until the food is no longer hot."""
    return math.log((food["packed_at"] - food["outside"]) / (food["served_at"] - food["outside"])) / food["cooling"]


def ride_limit(cfg: dict) -> float:
    """Minutes left for the road once packing, gate and door are paid for."""
    f = cfg["food"]
    return hot_minutes(f) - f["before_ride"] - f["after_ride"]


def to_metres(lat: float, lon: float) -> tuple[float, float]:
    return (lon - CENTRE[0]) * METRES_X, (lat - CENTRE[1]) * 111320


def to_degrees(x: float, y: float) -> tuple[float, float]:
    return round(CENTRE[1] + y / 111320, 5), round(CENTRE[0] + x / METRES_X, 5)


@dataclass
class City:
    x: np.ndarray
    y: np.ndarray
    out: list[list[tuple[int, float]]]  # minutes along each road that leaves a junction
    main: np.ndarray  # junctions from which the whole city can be reached and left
    blocks: dict[str, np.ndarray]
    block_node: np.ndarray

    def nearest(self, x: float, y: float) -> tuple[int, float]:
        d = np.where(self.main, (self.x - x) ** 2 + (self.y - y) ** 2, np.inf)
        i = int(d.argmin())
        return i, math.sqrt(d[i])

    def ride(self, start: int, limit: float) -> dict[int, float]:
        """Minutes to every junction within the limit, by the quickest legal way (Dijkstra)."""
        best, heap = {start: 0.0}, [(0.0, start)]
        while heap:
            t, i = heapq.heappop(heap)
            if t > best[i]:
                continue
            for j, m in self.out[i]:
                u = t + m
                if u <= limit and u < best.get(j, math.inf):
                    best[j] = u
                    heapq.heappush(heap, (u, j))
        return best


def _connected(out: list[list], back: list[list]) -> np.ndarray:
    """The largest set of junctions that can all reach each other: a scooter must be able to go and to come home."""

    def walk(start: int, roads: list[list]) -> set[int]:
        seen, todo = {start}, [start]
        while todo:
            for j, _ in roads[todo.pop()]:
                if j not in seen:
                    seen.add(j)
                    todo.append(j)
        return seen

    hub = max(range(len(out)), key=lambda i: len(out[i]) + len(back[i]))
    best: set[int] = set()
    left = set(range(len(out)))
    while len(left) > len(best):
        both = walk(hub, out) & walk(hub, back)
        best = max(best, both, key=len)
        left -= both
        if len(best) > len(out) / 2:
            break
        hub = min(left)
    mask = np.zeros(len(out), dtype=bool)
    mask[list(best)] = True
    return mask


def load(root: Path, cfg: dict) -> City:
    con, d = duckdb.connect(), (root / "data").as_posix()
    n = con.execute(f"SELECT x, y FROM '{d}/nodes.parquet' ORDER BY node").fetchnumpy()
    x, y = n["x"].astype(float), n["y"].astype(float)
    out: list[list] = [[] for _ in x]
    back: list[list] = [[] for _ in x]
    speed = cfg["scooter"]
    for a, b, metres, kind, way in con.execute(f"SELECT a, b, metres, class, way FROM '{d}/edges.parquet'").fetchall():
        m = metres * 0.06 / speed[kind]
        if way != "backward":
            out[a].append((b, m))
            back[b].append((a, m))
        if way != "forward":
            out[b].append((a, m))
            back[a].append((b, m))
    main = _connected(out, back)
    b = con.execute(f"SELECT * FROM '{d}/blocks.parquet' ORDER BY gx, gy").fetchnumpy()
    blocks = {k: np.asarray(v) for k, v in b.items() if k != "sector"}
    blocks["sector"] = np.array([v if v and v.isdigit() else None for v in np.ma.filled(b["sector"], "")], dtype=object)
    city = City(x, y, out, main, blocks, np.full(len(b["gx"]), -1))
    for i, (gx, gy) in enumerate(zip(b["gx"], b["gy"], strict=True)):
        node, gap = city.nearest((gx + 0.5) * CELL, (gy + 0.5) * CELL)
        if gap <= 300:  # farther than this, no road reaches the block
            city.block_node[i] = node
    return city


def in_gurugram(blocks: dict[str, np.ndarray]) -> np.ndarray:
    """A block belongs to the city that most of its nearest addresses name (a sixth of the area is Delhi)."""
    gx, gy = blocks["gx"].astype(float), blocks["gy"].astype(float)
    told = np.flatnonzero(blocks["gurugram"] + blocks["delhi"])
    lead = (blocks["gurugram"] - blocks["delhi"])[told]
    out = np.zeros(len(gx), dtype=bool)
    for i in range(len(gx)):
        d = (gx[told] - gx[i]) ** 2 + (gy[told] - gy[i]) ** 2
        near = d <= np.partition(d, 7)[7]  # every block as near as the eighth: picking among ties would differ between computers
        out[i] = np.sign(lead[near]).sum() > 0
    return out
