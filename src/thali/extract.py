"""Cut three Overture Maps files down to what the study needs: a road graph, a grid of blocks and the larger buildings."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

log = logging.getLogger(__name__)

CENTRE = (77.045, 28.445)
RADIUS = 11_000  # metres
CELL = 250  # metres
METRES_X = "111320 * cos(radians(28.445))"
# A motorway is closed to two-wheelers, and the rest of this list is not a road a scooter should use.
CLOSED = "('motorway', 'footway', 'steps', 'path', 'cycleway', 'pedestrian', 'track', 'bridleway')"
NOT_HOMES = "('commercial', 'industrial', 'education', 'medical', 'religious', 'civic', 'outbuilding', 'transportation', 'service', 'agricultural', 'entertainment', 'military')"
KINDS = {
    "offices": "basic_category IN ('corporate_or_business_office', 'professional_service', 'technical_service', 'b2b_office_and_professional_service', 'financial_service', 'media_service', 'design_service')",
    "food": "basic_category IN ('restaurant', 'casual_eatery', 'fast_food_restaurant', 'food_service', 'food_and_drink', 'food_truck_stand')",
    "shops": "basic_category IN ('shopping', 'fashion_and_apparel_store', 'food_and_beverage_store', 'electronics_store', 'pharmacy_and_drug_store', 'hardware_home_and_garden_store', 'specialty_store',"
    " 'convenience_store', 'laundry_service', 'flowers_and_gifts_store', 'personal_or_beauty_service', 'shopping_mall', 'bank_or_credit_union', 'restaurant', 'casual_eatery', 'fast_food_restaurant', 'cafe')",
    "agencies": "basic_category = 'real_estate_service'",
}


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial; SET memory_limit = '2GB'")
    con.execute(f"CREATE MACRO mx(lon) AS (lon - {CENTRE[0]}) * {METRES_X}")
    con.execute(f"CREATE MACRO my(lat) AS (lat - {CENTRE[1]}) * 111320")
    con.execute(f"CREATE MACRO inside(x, y) AS x * x + y * y < {RADIUS}::DOUBLE * {RADIUS}")
    return con


def roads(con: duckdb.DuckDBPyConnection, source: Path, out: Path) -> None:
    """Every stretch between two junctions, or between two bends, becomes one edge."""
    con.execute(f"""
        CREATE TEMP TABLE road AS
        SELECT id, class, name, ST_GeomFromWKB(wkb) AS g,
            len(list_filter(access_restrictions, lambda r: r.access_type = 'denied' AND r."when".heading = 'backward' AND r."when".mode IS NULL AND r."when".during IS NULL)) > 0 AS no_back,
            len(list_filter(access_restrictions, lambda r: r.access_type = 'denied' AND r."when".heading = 'forward' AND r."when".mode IS NULL AND r."when".during IS NULL)) > 0 AS no_go,
            list_transform(connectors, lambda c: c."at") AS ats
        FROM '{source.as_posix()}' WHERE subtype = 'road' AND coalesce(class, '') NOT IN {CLOSED}
          AND NOT coalesce(len(list_filter(access_restrictions, lambda r: r.access_type = 'denied' AND r."when".heading IS NULL AND r."when".during IS NULL
              AND (r."when".mode IS NULL OR list_has_any(r."when".mode, ['motorcycle', 'motor_vehicle', 'vehicle'])))) > 0, false)
    """)
    # Junction positions, plus bends that a straight line would miss by more than 12 metres.
    con.execute("""
        CREATE TEMP TABLE stops AS
        WITH bends AS (
            SELECT id, unnest(ST_Dump(ST_Points(ST_Simplify(g, 0.00012)))).geom AS pt FROM road
        ), marks AS (
            SELECT id, unnest(ats) AS f FROM road
            UNION SELECT id, ST_LineLocatePoint(g, pt) FROM bends JOIN road USING (id)
        )
        SELECT DISTINCT id, round(f, 7) AS f, ST_LineInterpolatePoint(g, f) AS pt FROM marks JOIN road USING (id)
    """)
    con.execute("""
        CREATE TEMP TABLE edge AS
        WITH s AS (SELECT id, f, round(mx(ST_X(pt))) AS x, round(my(ST_Y(pt))) AS y FROM stops),
        e AS (SELECT id, f, x, y, lead(f) OVER w AS f2, lead(x) OVER w AS x2, lead(y) OVER w AS y2 FROM s WINDOW w AS (PARTITION BY id ORDER BY f))
        SELECT x, y, x2, y2, class, name, no_back, no_go,
            greatest(1, (f2 - f) * ST_Length(ST_Transform(g, 'EPSG:4326', 'EPSG:32643', always_xy := true))) AS metres
        FROM e JOIN road USING (id) WHERE f2 IS NOT NULL AND (x, y) <> (x2, y2) AND inside(x, y) AND inside(x2, y2)
    """)
    con.execute("CREATE TEMP TABLE node AS SELECT row_number() OVER (ORDER BY x, y) - 1 AS node, x, y FROM (SELECT x, y FROM edge UNION SELECT x2, y2 FROM edge)")
    con.execute(f"""
        COPY (SELECT a.node::INTEGER AS a, b.node::INTEGER AS b, round(metres, 1)::FLOAT AS metres, coalesce(class, 'unknown') AS class, name,
                CASE WHEN no_back AND no_go THEN 'both' WHEN no_back THEN 'forward' WHEN no_go THEN 'backward' ELSE 'both' END AS way
              FROM edge e JOIN node a ON (a.x, a.y) = (e.x, e.y) JOIN node b ON (b.x, b.y) = (e.x2, e.y2) ORDER BY a, b, metres)
        TO '{(out / "edges.parquet").as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """)
    con.execute(
        f"COPY (SELECT node::INTEGER AS node, x::INTEGER AS x, y::INTEGER AS y FROM node ORDER BY node) TO '{(out / 'nodes.parquet').as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
    )


def blocks(con: duckdb.DuckDBPyConnection, places: Path, buildings: Path, out: Path) -> None:
    """Homes and business places in squares of 250 metres. No name, phone number or address is kept, only counts."""
    con.execute(f"""
        CREATE TEMP TABLE place AS
        SELECT * FROM (SELECT mx(lon) AS x, my(lat) AS y, basic_category, addresses[1].postcode AS postcode, addresses[1].freeform AS line, names.primary AS name
                       FROM '{places.as_posix()}' WHERE coalesce(operating_status, 'open') = 'open' AND confidence >= 0.4) WHERE inside(x, y)
    """)
    con.execute(f"""
        CREATE TEMP TABLE building AS
        SELECT * FROM (
            SELECT mx(ST_X(ST_Centroid(g))) AS x, my(ST_Y(ST_Centroid(g))) AS y, ST_Area(g) * 111320 * {METRES_X} AS area, subtype, class, num_floors AS floors,
                ST_MinimumRotatedRectangle(g) AS box
            FROM (SELECT ST_GeomFromWKB(wkb) AS g, subtype, class, num_floors FROM '{buildings.as_posix()}')) WHERE inside(x, y)
    """)
    counts = ", ".join(f"count(*) FILTER ({w}) AS {k}" for k, w in KINDS.items())
    con.execute(f"""
        COPY (
          WITH p AS (SELECT floor(x / {CELL})::INTEGER AS gx, floor(y / {CELL})::INTEGER AS gy, count(*) AS places, {counts},
                       count(*) FILTER (postcode LIKE '122%' OR postcode LIKE '123%') AS gurugram, count(*) FILTER (postcode LIKE '11%') AS delhi
                     FROM place GROUP BY gx, gy),
          said AS (SELECT floor(x / {CELL})::INTEGER AS sx, floor(y / {CELL})::INTEGER AS sy, regexp_extract(line || ' ' || name, '(?i)sector[ -]*([0-9]{{1,3}})', 1) AS sector FROM place),
          near AS (SELECT sx + dx AS gx, sy + dy AS gy, sector, count(*) AS n FROM said, (SELECT unnest([-1, 0, 1]) AS dx), (SELECT unnest([-1, 0, 1]) AS dy) WHERE sector <> '' GROUP BY 1, 2, 3),
          vote AS (SELECT gx, gy, arg_max(sector, n) AS sector FROM near GROUP BY gx, gy HAVING max(n) >= 3 AND max(n) >= 0.4 * sum(n)),
          b AS (SELECT floor(x / {CELL})::INTEGER AS gx, floor(y / {CELL})::INTEGER AS gy, count(*) AS buildings,
                  coalesce(sum(area) FILTER (home AND NOT tower), 0)::INTEGER AS low, coalesce(sum(area) FILTER (home AND tower), 0)::INTEGER AS towers
                FROM (SELECT *, coalesce(subtype, '') NOT IN {NOT_HOMES} AND area BETWEEN 30 AND 3000 AS home, coalesce(class = 'apartments' OR floors > 5, false) AS tower FROM building) GROUP BY gx, gy)
          SELECT gx, gy, coalesce(buildings, 0) AS buildings, coalesce(low, 0) AS low, coalesce(towers, 0) AS towers, coalesce(places, 0) AS places,
            {", ".join(f"coalesce({k}, 0) AS {k}" for k in KINDS)}, coalesce(gurugram, 0) AS gurugram, coalesce(delhi, 0) AS delhi, sector
          FROM p FULL JOIN b USING (gx, gy) LEFT JOIN vote USING (gx, gy) ORDER BY gx, gy)
        TO '{(out / "blocks.parquet").as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """)
    con.execute(f"""
        COPY (
          WITH c AS (SELECT x, y, area, class = 'apartments' OR floors > 5 AS tower, floors, ST_ExteriorRing(box) AS r FROM building WHERE area >= 260 OR floors IS NOT NULL),
          s AS (SELECT *, mx(ST_X(ST_PointN(r, 1))) AS x1, my(ST_Y(ST_PointN(r, 1))) AS y1, mx(ST_X(ST_PointN(r, 2))) AS x2, my(ST_Y(ST_PointN(r, 2))) AS y2,
                  mx(ST_X(ST_PointN(r, 3))) AS x3, my(ST_Y(ST_PointN(r, 3))) AS y3 FROM c)
          SELECT x::INTEGER AS x, y::INTEGER AS y, round(sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2))::INTEGER AS wide, round(sqrt((x3 - x2) ** 2 + (y3 - y2) ** 2))::INTEGER AS deep,
            round(degrees(atan2(y2 - y1, x2 - x1)))::INTEGER AS turn, coalesce(tower, false) AS tower, floors::INTEGER AS floors
          FROM s ORDER BY x, y)
        TO '{(out / "buildings.parquet").as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """)


def run(folder: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = connect()
    roads(con, folder / "roads.parquet", out)
    blocks(con, folder / "places.parquet", folder / "buildings.parquet", out)
    for f in sorted(out.glob("*.parquet")):
        log.info("%s: %d rows, %.2f MB", f.name, con.execute(f"SELECT count(*) FROM '{f.as_posix()}'").fetchone()[0], f.stat().st_size / 1e6)
