"""thali run: study the city and write the fieldwork pack, chart and page. thali place LAT LON: what a kitchen at one spot could reach. thali extract FOLDER: refresh the data from Overture Maps files."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from . import checks, study
from .city import load, ride_limit, settings, to_metres

log = logging.getLogger("thali")


def run(root: Path) -> dict:
    from . import charts, reports, site  # slow to load, and only needed here

    cfg = settings(root)
    found = study.run(root, cfg)
    found["problems"] = checks.problems(found, cfg)
    if bad := {k: v for k, v in found["problems"].items() if v}:
        raise ValueError(f"checks failed: {bad}")
    reports.write(root, found, cfg)
    charts.draw(found, root / "assets")
    site.write_page(root / "docs" / "index.html", site.page_data(root, found, cfg))
    best = found["shortlist"][0]
    log.info("%d market blocks compared, best: %s (%.0f%%)", len(found["sites"]), reports.label(best), 100 * best["score"])
    return found


def place(root: Path, lat: float, lon: float) -> str:
    cfg = settings(root)
    city = load(root, cfg)
    node, gap = city.nearest(*to_metres(lat, lon))
    if gap > 500:
        raise ValueError("no road within 500 metres of that spot; the study covers 11 km around the centre of Gurugram")
    d = cfg["demand"]
    homes, offices, _ = study.demand(city.blocks, study.in_gurugram(city.blocks), d["homes"], d["low_floors"], d["tower_floors"])
    times = city.ride(node, ride_limit(cfg))
    ok = np.array([int(n) in times for n in city.block_node])
    return f"Within {ride_limit(cfg):.1f} minutes on the road: {homes[ok].sum():.0%} of home space and {offices[ok].sum():.0%} of office places in Gurugram"


def main() -> None:
    p = argparse.ArgumentParser(prog="thali", description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd(), help="folder with config.yml")
    todo = p.add_subparsers(dest="command", required=True)
    todo.add_parser("run", help="study the city and write everything")
    c = todo.add_parser("place", help="test one spot")
    c.add_argument("lat", type=float)
    c.add_argument("lon", type=float)
    x = todo.add_parser("extract", help="cut roads.parquet, buildings.parquet and places.parquet down to the data folder")
    x.add_argument("folder", type=Path)
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("matplotlib").setLevel(logging.WARNING)
    try:
        if a.command == "run":
            run(a.root)
        elif a.command == "place":
            print(place(a.root, a.lat, a.lon))
        else:
            from . import extract

            extract.run(a.folder, a.root / "data")
    except (OSError, ValueError) as e:
        log.error("%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
