"""Write docs/index.html: one self-contained page with the road graph, the blocks and the buildings packed inside it, so that every ride is worked out live in the browser."""

from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path

import duckdb
import numpy as np

from .reports import label, map_link

WAYS = {"both": 0, "forward": 1, "backward": 2}


def pack(arrays: dict[str, np.ndarray]) -> dict:
    """Arrays one after the other, squeezed and written as text. The longest number type comes first, so that each array starts where JavaScript can read it."""
    names = sorted(arrays, key=lambda k: -arrays[k].itemsize)
    raw = b"".join(arrays[k].astype(arrays[k].dtype.newbyteorder("<")).tobytes() for k in names)
    return {"parts": [[k, arrays[k].dtype.name, len(arrays[k])] for k in names], "data": base64.b64encode(zlib.compress(raw, 9)).decode("ascii")}


def page_data(root: Path, found: dict, cfg: dict) -> dict:
    city, d, con = found["city"], (root / "data").as_posix(), duckdb.connect()
    new = np.full(len(city.x), -1, dtype=np.int32)
    new[city.main] = np.arange(city.main.sum())
    kinds = list(cfg["scooter"])
    a, b, metres, kind, way = (np.array(c) for c in zip(*con.execute(f"SELECT a, b, metres, class, way FROM '{d}/edges.parquet' ORDER BY a, b, metres").fetchall(), strict=True))
    keep = city.main[a] & city.main[b]
    hut = con.execute(f"SELECT x, y, wide, deep, turn, tower, floors FROM '{d}/buildings.parquet' WHERE wide * deep >= 400 OR tower ORDER BY wide * deep DESC, x, y").fetchnumpy()
    usual = np.where(np.ma.filled(hut["tower"], False), cfg["demand"]["tower_floors"], cfg["demand"]["low_floors"])
    floors = np.where(np.ma.getmaskarray(hut["floors"]), usual, np.ma.filled(hut["floors"], 0))
    blocks = np.flatnonzero((city.block_node >= 0) & (found["both"] > 0))
    arrays = {
        "a": new[a[keep]].astype(np.uint32),
        "b": new[b[keep]].astype(np.uint32),
        "node": new[city.block_node[blocks]].astype(np.uint32),
        "homes": found["homes"][blocks].astype(np.float32),
        "offices": found["offices"][blocks].astype(np.float32),
        "x": city.x[city.main].astype(np.int16),
        "y": city.y[city.main].astype(np.int16),
        "dm": np.round(metres[keep].astype(float) * 10).astype(np.uint16),
        "hx": hut["x"].astype(np.int16),
        "hy": hut["y"].astype(np.int16),
        "kind": np.array([kinds.index(k) for k in kind[keep]], dtype=np.uint8),
        "way": np.array([WAYS[w] for w in way[keep]], dtype=np.uint8),
        "hw": np.clip(hut["wide"], 6, 255).astype(np.uint8),
        "hd": np.clip(hut["deep"], 6, 255).astype(np.uint8),
        "ht": (hut["turn"] % 180).astype(np.uint8),
        "hf": np.clip(floors, 1, 60).astype(np.uint8),
    }
    c = found["circle"]
    worst = found["sites"][c["worst"]]
    return {
        "pack": pack(arrays),
        "kinds": kinds,
        "scooter": cfg["scooter"],
        "food": cfg["food"],
        "weight": cfg["demand"]["homes"],
        "short": [
            {k: s[k] for k in ("rank", "homes", "offices", "score", "steady", "food", "shops", "agencies", "day", "stop")}
            | {"name": label(s), "node": int(new[s["node"]]), "map": map_link(s)}
            for s in found["shortlist"]
        ],
        "nets": [{"nodes": [int(new[found["sites"][i]["node"]]) for i in n["sites"]], "both": n["both"], "busiest": n["busiest"]} for n in found["networks"]],
        "facts": {
            "sites": len(found["sites"]),
            "trials": found["trials"],
            "km": round(float(metres.sum()) / 1000),
            "buildings": int(city.blocks["buildings"].sum()),
            "places": int(city.blocks["places"].sum()),
            "offices": int(city.blocks["offices"][found["here"]].sum()),
            "radius": c["radius"],
            "cold": c["cold"],
            "guess": c["guess"],
            "real": c["real"],
            "worst": label(worst),
        },
    }


def write_page(out: Path, data: dict) -> None:
    template = Path(__file__).with_name("site.html").read_text(encoding="utf-8")
    if template.count("/*DATA*/null") != 1:
        raise ValueError("the page template has no single data slot")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*DATA*/null", text), encoding="utf-8", newline="\n")
