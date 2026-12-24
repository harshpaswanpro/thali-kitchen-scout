import base64
import csv
import json
import re
import zlib

import numpy as np
import pytest
from openpyxl import load_workbook

from thali import reports, site


@pytest.fixture(scope="session")
def page(root):
    text = (root / "docs/index.html").read_text(encoding="utf-8")
    return text, json.loads(re.search(r"^const D=(.*);$", text, re.M).group(1))


def test_packed_numbers_come_back():
    p = site.pack({"small": np.array([1, 2, 3], dtype=np.uint8), "big": np.array([70_000], dtype=np.uint32), "part": np.array([0.5], dtype=np.float32)})
    raw = zlib.decompress(base64.b64decode(p["data"]))
    assert [x[0] for x in p["parts"]] == ["big", "part", "small"]
    assert np.frombuffer(raw, "<u4", 1)[0] == 70_000 and list(raw[8:]) == [1, 2, 3]


def test_the_page_is_up_to_date(root, found, cfg, page):
    fresh = json.loads(json.dumps(site.page_data(root, found, cfg)))
    fresh.pop("pack"), page[1].get("pack")
    assert fresh == {k: v for k, v in page[1].items() if k != "pack"}


def test_the_page_needs_nothing_from_outside(page):
    text = page[0]
    assert not re.search(r"""(?:src|href)=["']https?:|@import|fetch\(""", text)
    assert "OpenStreetMap contributors" in text and "prefers-reduced-motion" in text


def test_the_csv_is_up_to_date(root, found):
    with (root / "reports/shortlist.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(int(r["rank"]), float(r["score"]), r["road"]) for r in rows] == [(s["rank"], round(s["score"], 4), s["road"]) for s in found["shortlist"]]


def test_the_pack_has_live_formulas_and_blank_rents(root, found, cfg, tmp_path):
    reports.workbook(found, cfg, tmp_path / "new.xlsx")
    new, old = load_workbook(tmp_path / "new.xlsx"), load_workbook(root / "reports/fieldwork_pack.xlsx")
    assert new.sheetnames == ["Shortlist", "Site visits", "How to score", "Broker calls", "Day plan", "Weekly update", "Assumptions"]
    for name in new.sheetnames:
        assert [[c.value for c in r] for r in new[name]] == [[c.value for c in r] for r in old[name]]
    visits = new["Site visits"]
    assert all(visits.cell(r, 7).value is None for r in range(2, visits.max_row + 1)), "a rent nobody has asked for must stay blank"
    assert visits["N2"].value.startswith("=IF(COUNT(I2:M2)=5")
    assert sum(s[1] for s in reports.SCORES) == 100


def test_three_days_with_four_stops_each(found):
    assert sorted((s["day"], s["stop"]) for s in found["shortlist"]) == [(d, n) for d in (1, 2, 3) for n in (1, 2, 3, 4)]
    assert found["visit_minutes"] < found["listed_minutes"]


def test_the_readme_quotes_this_run(root, found):
    text = (root / "README.md").read_text(encoding="utf-8")
    last, c = found["networks"][-1], found["circle"]
    for quote in [
        f"{len(found['sites'])} market blocks",
        f"**{last['both']:.0%}**",
        f"{last['busiest']:.0%}",
        f"{c['cold']:.0%} of the demand",
        f"from {c['guess']:.0%} to {c['real']:.0%}",
        f"{found['visit_minutes']:.0f} minutes instead of {found['listed_minutes']:.0f}",
        f"{found['ride_limit']:.1f} minutes",
        *[f"| {n} | {k['both']:.0%} | {k['busiest']:.0%} |" for n, k in enumerate(found["networks"], 1)],
        *[f"| {s['rank']} | {reports.label(s)} | {s['homes']:.0%} | {s['offices']:.0%} | {s['steady']} of 27 |" for s in found["shortlist"][:5]],
    ]:
        assert quote in text, quote
