"""Checks on the data and the result. One failure stops the run."""

from __future__ import annotations

import numpy as np


def problems(found: dict, cfg: dict) -> dict[str, int]:
    """Every value must be 0."""
    city, b, sites, short = found["city"], found["city"].blocks, found["sites"], found["shortlist"]
    lonely = int((city.block_node < 0).sum())
    nets = [n["both"] for n in found["networks"]]
    return {
        "roads that lead to an unknown junction": sum(not 0 <= j < len(city.x) for roads in city.out for j, _ in roads),
        "rides that take no time or go backwards": sum(m <= 0 for roads in city.out for _, m in roads),
        "city split in two (under 80% of junctions connected)": int(city.main.mean() < 0.8),
        "blocks counted twice": len(b["gx"]) - len(set(zip(b["gx"].tolist(), b["gy"].tolist(), strict=True))),
        "negative counts": int(sum((b[k] < 0).sum() for k in ("buildings", "low", "towers", "offices", "food", "shops", "agencies"))),
        "too many blocks without a road (over 5%)": int(lonely > 0.05 * len(b["gx"])),
        "shares of homes or offices that do not add up to 1": sum(abs(found[k].sum() - 1) > 1e-9 for k in ("homes", "offices", "both")),
        "demand counted outside Gurugram": int((found["both"][~found["here"]] > 0).sum()),
        "sites that are not on a road": sum(not city.main[s["node"]] for s in sites),
        "sites whose own block is not reached": int((np.isinf(found["minutes"]).all(axis=1)).sum()),
        "shortlisted sites next door to each other": sum(np.hypot(a["x"] - c["x"], a["y"] - c["y"]) < cfg["sites"]["apart"] for i, a in enumerate(short) for c in short[:i]),
        "shortlist shorter than asked for": cfg["sites"]["shortlist"] - len(short),
        "a kitchen added that lowers the reach": sum(y < x for x, y in zip(nets, nets[1:], strict=False)),
    }
