"""The fieldwork pack: an Excel tracker with live formulas for site visits, broker calls and the weekly update, and the same shortlist as CSV."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HEAD, FILL_IN = PatternFill("solid", fgColor="8A2B1D"), PatternFill("solid", fgColor="FFF4D6")
# What to judge on the spot, how much it counts, and what a 5 looks like. The weights are a starting point for the founders to change.
SCORES = [
    ("Rider access", 25, "5: riders can stop at the door and leave in both directions"),
    ("Water, power and gas", 25, "5: all three connected, with enough load for a kitchen"),
    ("Exhaust and drainage", 20, "5: a duct can reach the roof and there is a floor drain"),
    ("Condition and size", 15, "5: ready to fit out, with room for cooking, packing and storage"),
    ("Owner and papers", 15, "5: owner met, food use allowed, papers seen"),
]
STATUS = ["Not started", "Broker called", "Visit booked", "Visited", "Shortlisted", "Dropped"]
ROWS = 60  # empty lines ready for sites and calls


def label(s: dict) -> str:
    return ", ".join(x for x in (s["road"], s["sector"]) if x) or f"{s['lat']}, {s['lon']}"


def map_link(s: dict) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={s['lat']},{s['lon']}"


def _sheet(wb: Workbook, name: str, head: list[str], widths: list[int], freeze: str = "C2"):
    ws = wb.create_sheet(name)
    ws.append(head)
    for c, w in zip(ws[1], widths, strict=True):
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(c.column)].width = w
    ws.freeze_panes = freeze
    return ws


def _choices(ws, cells: str, options: list | None = None, low: int = 1, high: int = 5) -> None:
    if options:
        v = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
    else:
        v = DataValidation(
            type="whole", operator="between", formula1=str(low), formula2=str(high), allow_blank=True, showErrorMessage=True, error=f"Give a whole number from {low} to {high}"
        )
    ws.add_data_validation(v)
    v.add(cells)


def workbook(found: dict, cfg: dict, out: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    short = found["shortlist"]
    ws = _sheet(
        wb,
        "Shortlist",
        ["Rank", "Area", "Homes reached hot", "Offices reached hot", "Combined", "Kept its place", "Food places nearby", "Property agencies nearby", "Day", "Stop", "Map"],
        [7, 46, 13, 13, 12, 14, 13, 14, 7, 7, 12],
    )
    for s in short:
        ws.append([s["rank"], label(s), s["homes"], s["offices"], s["score"], f"{s['steady']} of {found['trials']}", s["food"], s["agencies"], s["day"], s["stop"], "Open map"])
        link = ws.cell(ws.max_row, 11)
        link.hyperlink, link.font = map_link(s), Font(color="0563C1", underline="single")
        for c in ws[ws.max_row][2:5]:
            c.number_format = "0%"

    n = len(SCORES)
    first, last = 9, 8 + n  # score columns I to M
    head = [
        "Site",
        "Area",
        "Status",
        "Visited on",
        "Address",
        "Size (sq ft)",
        "Rent a month (Rs)",
        "Deposit (Rs)",
        *[s[0] for s in SCORES],
        "Score out of 100",
        "Rent per sq ft",
        "Next step",
        "By when",
    ]
    ws = _sheet(wb, "Site visits", head, [7, 44, 14, 13, 34, 11, 14, 13, *[13] * n, 12, 11, 34, 13])
    a, z = get_column_letter(first), get_column_letter(last)
    for r in range(2, ROWS + 2):
        s = short[r - 2] if r - 2 < len(short) else None
        ws.cell(r, 1, r - 1)
        if s:
            ws.cell(r, 2, label(s))
            ws.cell(r, 3, STATUS[0])
        parts = "+".join(f"{get_column_letter(first + k)}{r}*'How to score'!$B${k + 2}" for k in range(n))
        ws.cell(r, last + 1, f"=IF(COUNT({a}{r}:{z}{r})={n},({parts})/SUM('How to score'!$B$2:$B${n + 1})*20,\"\")")
        ws.cell(r, last + 2, f'=IF(AND(F{r}>0,G{r}>0),G{r}/F{r},"")')
        ws.cell(r, last + 1).number_format = "0"
        ws.cell(r, last + 2).number_format = "0.0"
        ws.cell(r, 4).number_format = ws.cell(r, last + 4).number_format = "dd mmm yyyy"
        for c in [*range(3, last + 1), last + 3, last + 4]:
            ws.cell(r, c).fill = FILL_IN
    _choices(ws, f"C2:C{ROWS + 1}", STATUS)
    _choices(ws, f"{a}2:{z}{ROWS + 1}")
    total = get_column_letter(last + 1)
    ws.conditional_formatting.add(f"{total}2:{total}{ROWS + 1}", CellIsRule(operator="between", formula=["70", "100"], fill=PatternFill("solid", bgColor="CFE8CF")))

    ws = _sheet(wb, "How to score", ["What to judge", "Weight", "What a 5 looks like"], [26, 10, 70], "A2")
    for row in SCORES:
        ws.append(row)
        ws.cell(ws.max_row, 2).fill = FILL_IN

    ws = _sheet(
        wb, "Broker calls", ["Date", "Broker or owner", "Phone", "Area", "What they offered", "Asking rent (Rs)", "Call back on", "Done"], [13, 26, 16, 44, 44, 15, 13, 9], "A2"
    )
    for r in range(2, ROWS + 2):
        for c in range(1, 9):
            ws.cell(r, c).fill = FILL_IN
        ws.cell(r, 1).number_format = ws.cell(r, 7).number_format = "dd mmm yyyy"
    areas = DataValidation(type="list", formula1=f"='Shortlist'!$B$2:$B${len(short) + 1}", allow_blank=True)
    ws.add_data_validation(areas)
    areas.add(f"D2:D{ROWS + 1}")
    _choices(ws, f"H2:H{ROWS + 1}", ["Yes", "No"])

    ws = _sheet(wb, "Day plan", ["Day", "Stop", "Area", "Property agencies nearby", "Map"], [7, 7, 46, 14, 12], "A2")
    for s in sorted(short, key=lambda s: (s["day"], s["stop"])):
        ws.append([s["day"], s["stop"], label(s), s["agencies"], "Open map"])
        ws.cell(ws.max_row, 5).hyperlink = map_link(s)
        ws.cell(ws.max_row, 5).font = Font(color="0563C1", underline="single")

    ws = _sheet(wb, "Weekly update", ["For the week starting", "", ""], [40, 16, 60], "A2")
    ws["B1"].number_format, ws["B1"].fill, ws["B1"].font = "dd mmm yyyy", FILL_IN, Font(bold=True)
    ws["C1"] = "Type the Monday in B1; the rest fills itself from the other sheets"
    end, week = ROWS + 1, '">="&$B$1'
    until = '"<"&$B$1+7'
    for name, formula in [
        ("Sites visited this week", f"=IF($B$1=\"\",\"\",COUNTIFS('Site visits'!$D$2:$D${end},{week},'Site visits'!$D$2:$D${end},{until}))"),
        ("Calls made this week", f"=IF($B$1=\"\",\"\",COUNTIFS('Broker calls'!$A$2:$A${end},{week},'Broker calls'!$A$2:$A${end},{until}))"),
        ("Sites visited so far", f"=COUNT('Site visits'!$D$2:$D${end})"),
        ("Sites shortlisted after a visit", f"=COUNTIF('Site visits'!$C$2:$C${end},\"Shortlisted\")"),
        ("Sites dropped", f"=COUNTIF('Site visits'!$C$2:$C${end},\"Dropped\")"),
        ("Best score so far", f"=IF(COUNT('Site visits'!{total}$2:{total}${end})=0,\"\",MAX('Site visits'!{total}$2:{total}${end}))"),
        ("Where", f"=IF(B7=\"\",\"\",INDEX('Site visits'!$B$2:$B${end},MATCH(B7,'Site visits'!{total}$2:{total}${end},0)))"),
        ("Calls still to return", f"=COUNTIF('Broker calls'!$H$2:$H${end},\"No\")"),
    ]:
        ws.append([name, formula])
    for name in ("What changed our mind this week", "What we need a decision on"):
        ws.append([name])
        ws.cell(ws.max_row, 2).fill = FILL_IN

    ws = _sheet(wb, "Assumptions", ["Setting", "Value", ""], [40, 16, 70], "A2")
    f = cfg["food"]
    for row in [
        ("Food when packed (C)", f["packed_at"], "Measure with a thermometer"),
        ("Coolest that still counts as hot (C)", f["served_at"], ""),
        ("Outside (C)", f["outside"], ""),
        ("Cooling a minute", f["cooling"], "Measure with the real box: the share of the difference to the outside that is lost each minute"),
        ("Minutes the food stays hot", round(found["hot_minutes"], 1), "Follows from the four numbers above"),
        ("Minutes before and after the ride", f["before_ride"] + f["after_ride"], "Time a few real deliveries"),
        ("Minutes left for the road", round(found["ride_limit"], 1), ""),
        *[(f"Speed on {k.replace('_', ' ')} roads (km/h)", v, "Ride the route and time it") for k, v in cfg["scooter"].items()],
    ]:
        ws.append(row)
    for name, n in found["problems"].items():
        ws.append([f"Check: {name}", n, "Must be 0, or the run stops"])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)


def write(root: Path, found: dict, cfg: dict) -> None:
    folder = root / "reports"
    workbook(found, cfg, folder / "fieldwork_pack.xlsx")
    keep = ["rank", "sector", "road", "lat", "lon", "homes", "offices", "score", "steady", "shops", "food", "agencies", "day", "stop"]
    with (folder / "shortlist.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(keep)
        w.writerows([round(s[k], 4) if isinstance(s[k], float) and k not in ("lat", "lon") else s[k] for k in keep] for s in found["shortlist"])
