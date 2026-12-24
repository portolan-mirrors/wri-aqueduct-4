#!/usr/bin/env python3
"""Behaviour of tools/build_data.py on a tiny synthetic release.

No download: the test writes a five-row CSV and a GeoPackage layer, then runs
build_collection with its own expected counts. It checks that exact duplicate
rows are dropped, conflicting duplicates stop the build, a polygon without a
CSV row survives the monthly-style LEFT JOIN with null values, the -9999 and
9999 sentinels are copied unchanged, categories become INTEGER, a bowtie
polygon is repaired, and wrong expected counts stop the build. Also checks the
SQL quoting with a directory name holding an apostrophe, and the --only and
zip guards.

    python3 tests/test_build.py
"""
from __future__ import annotations

import copy
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

try:
    import duckdb
except ImportError:
    print("skip: duckdb not installed (pip install -r requirements.txt)")
    raise SystemExit(0)

import build_data as bd  # noqa: E402

errors: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("ok    " if cond else "FAIL  ") + msg)
    if not cond:
        errors.append(msg)


SPEC = {
    "id": "t", "layer": "basins", "key": "pfaf_id", "gdb_key": "PFAF_ID",
    "keep_unmatched_polygons": True, "tile_keep": ["pfaf_id"], "tile_patterns": [],
    "styles": [{"label_column": "bws_label", "category_column": "bws_cat"}],
}
EXP = {"csv_rows": 4, "polygons": 4, "rows": 4, "polygons_without_csv_row": 1,
       "csv_keys_without_polygon": [9], "empty_polygons": 0}
CSV = """pfaf_id,bws_raw,bws_cat,bws_label
1,0.05,0.0,Low (<10%)
1,0.05,0.0,Low (<10%)
2,9999,4.0,Extremely High (>80%)
9,-9999,-9999.0,No Data
"""
POLYS = {
    1: "POLYGON((0 0,1 0,1 1,0 1,0 0))",
    2: "POLYGON((2 0,3 1,3 0,2 1,2 0))",  # bowtie: invalid, repaired
    3: "POLYGON((4 0,5 0,5 1,4 1,4 0))",  # no CSV row
    4: "POLYGON((6 0,7 0,7 1,6 1,6 0))",
}


def fixture(tmp: Path, csv: str = CSV) -> tuple[Path, Path]:
    csv_path = tmp / "t.csv"
    # Polygon 4 has a CSV row after this fixture's duplicates are dropped.
    csv_path.write_text(csv + "4,0.3,2.0,Medium - High (20-40%)\n")
    gpkg = tmp / "t.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    con = connect()
    values = ", ".join(f"({k}, ST_GeomFromText('{w}'))" for k, w in POLYS.items())
    con.execute(f"""COPY (SELECT * FROM (VALUES {values}) v("PFAF_ID", Shape))
                    TO {bd.lit(gpkg)} (FORMAT gdal, DRIVER 'GPKG', LAYER_NAME 'basins', LAYER_CREATION_OPTIONS 'GEOMETRY_NAME=Shape',
                    SRS 'EPSG:4326')""")
    return csv_path, gpkg


def connect():
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute("SET geometry_always_xy = true")
    return con


def run(tmp: Path, csv: Path, gpkg: Path, exp: dict) -> dict:
    report: dict = {}
    bd.build_collection(connect(), SPEC, gpkg, csv, tmp / "out", report, exp=exp, tiles=False)
    return report


def stops(fn) -> str | None:
    try:
        fn()
    except SystemExit as exc:
        return str(exc)
    return None


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d) / "O'Brien work"  # an apostrophe in every SQL path literal
    tmp.mkdir()
    exp = dict(EXP, csv_rows=5, rows=4, csv_keys_without_polygon=[9])
    csv, gpkg = fixture(tmp)
    rep = run(tmp, csv, gpkg, exp)["t"]
    ok(rep["csv_exact_duplicates_dropped"] == 1, "an exact duplicate CSV row is dropped")
    ok(rep["polygons_without_csv_row"] == 1 and rep["rows"] == 4,
       "a polygon without a CSV row is kept by the LEFT JOIN")
    ok(rep["invalid_polygons_repaired"] == 1, "the bowtie polygon is counted as repaired")
    out = tmp / "out" / "t" / "t.parquet"
    con = connect()
    rows = dict(con.execute(
        f"SELECT pfaf_id, {{'raw': bws_raw, 'cat': bws_cat}} FROM read_parquet({bd.lit(out)})"
    ).fetchall())
    ok(rows[2] == {"raw": 9999.0, "cat": 4}, "the 9999 sentinel is copied unchanged")
    ok(rows[3] == {"raw": None, "cat": None}, "the unmatched polygon has null values")
    ctype = con.execute(f"SELECT typeof(bws_cat) FROM read_parquet({bd.lit(out)}) LIMIT 1").fetchone()[0]
    ok(ctype == "INTEGER", "the category column is INTEGER")
    valid = con.execute(f"""SELECT bool_and(ST_IsValid(geometry))
                            FROM read_parquet({bd.lit(out)})""").fetchone()[0]
    ok(valid, "every output geometry is valid")
    ok(rep["labels"]["bws_label"][0][:2] == [0, "Low (<10%)"],
       "the label profile pairs each category with its label")
    ok(":4" in rep["row_hash"], "the row hash carries the row count")
    rep2 = run(tmp, csv, gpkg, exp)["t"]
    ok(rep2["row_hash"] == rep["row_hash"], "a rebuild of the same input has the same row hash")

    conflicting = CSV.replace("1,0.05,0.0,Low (<10%)\n1,0.05", "1,0.05,0.0,Low (<10%)\n1,0.06", 1)
    csv_c, gpkg_c = fixture(tmp, conflicting)
    msg = stops(lambda: run(tmp, csv_c, gpkg_c, exp))
    ok(msg is not None and "repeat" in msg, "conflicting rows for one key stop the build")

    for field, wrong in [("rows", 5), ("polygons_without_csv_row", 0),
                         ("csv_keys_without_polygon", []), ("csv_rows", 4)]:
        bad = copy.deepcopy(exp)
        bad[field] = wrong
        csv, gpkg = fixture(tmp)
        msg = stops(lambda: run(tmp, csv, gpkg, bad))
        ok(msg is not None and msg.startswith("guard failed"), f"a wrong {field} stops the build")

    junk = Path(d) / "junk.zip"
    junk.write_bytes(b"<html>error</html>")
    ok(stops(lambda: bd.fetch_zip(Path(d), junk)) is not None, "an invalid --zip is refused")
    inside = Path(d) / "w" / "src" / "unzipped" / "a.zip"
    inside.parent.mkdir(parents=True)
    with zipfile.ZipFile(inside, "w") as z:
        z.writestr("x.txt", "x")
    ok(stops(lambda: bd.extract(inside, Path(d) / "w")) is not None,
       "a zip inside the extraction directory is refused, not deleted")
    ok(inside.exists(), "the refused zip is still there")

    sys.argv = ["build_data.py", "--work", d, "--only", "baseline_annual"]
    msg = stops(bd.main)
    ok(msg is not None and "unknown collection" in msg, "an unknown --only id stops the build")

if errors:
    raise SystemExit(f"{len(errors)} build check(s) failed")
print("build checks passed")
