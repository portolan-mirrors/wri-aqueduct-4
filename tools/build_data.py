#!/usr/bin/env python3
"""Build the three Aqueduct 4.0 collections from WRI's download zip.

    python3 tools/build_data.py --work ../wri-aqueduct-4-work [--zip PATH]

Steps, per collection (see tools/aqueduct.py for the column lists):

1. Read the sub-basin polygons from the FileGDB in the zip and the indicator
   table from the CSV of the same name. The CSV is WRI's table of record. The
   GDB copy of the same table carries join artifacts (OBJECTID, fid_1,
   pfaf_id_1, string_id_1, aq30_id_1, Shape_Leng), so only its geometry is used.
2. Drop exact duplicate CSV rows (4 in baseline_annual and 1 in
   baseline_monthly, all for sub-basin 353020), and join on the key column.
3. Repair invalid polygons with ST_MakeValid, keep the polygon parts, and write
   MULTIPOLYGON in OGC:CRS84 (the GDB is EPSG:4326, longitude/latitude).
4. Cast the `*_cat` category columns from DOUBLE to INTEGER (every value is a
   whole number). Every other value is copied unchanged, including WRI's
   -9999 / 9999 / -1 / 1 sentinel values.
5. Hilbert-sort and add a bbox column with gpio, then tile a column subset to
   PMTiles with tippecanoe.

Guards: the row count, key uniqueness and join coverage are checked against
the numbers in tools/aqueduct.py EXPECTED, and the build stops on a mismatch.

Writes <work>/publish/<collection>/<collection>.{parquet,pmtiles} and
tools/build_report.json (row counts, row hashes, bbox, columns, category
profiles), which tools/make_catalog.py and tools/sync.py read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aqueduct as aq  # noqa: E402

import duckdb  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_zip(work: Path, given: Path | None) -> Path:
    if given:
        return given
    dest = work / "src" / Path(aq.ZIP_URL).name
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    print(f"download {aq.ZIP_URL}", flush=True)
    req = urllib.request.Request(aq.ZIP_URL, headers={"User-Agent": aq.USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.rename(dest)
    return dest


def extract(zip_path: Path, work: Path) -> Path:
    out = work / "src" / "unzipped"
    marker = out / ".zip-sha256"
    digest = sha256(zip_path)
    if marker.exists() and marker.read_text() == digest:
        return out
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            # Refuse absolute paths and parent references in member names.
            p = Path(m.filename)
            if p.is_absolute() or ".." in p.parts:
                raise SystemExit(f"unsafe member name in zip: {m.filename}")
        z.extractall(out)
    marker.write_text(digest)
    return out


def find_one(root: Path, pattern: str) -> Path:
    hits = sorted(root.rglob(pattern))
    if len(hits) != 1:
        raise SystemExit(f"expected one match for {pattern} under {root}, found {hits}")
    return hits[0]


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(f"guard failed: {msg}")


def build_collection(con, spec: dict, gdb: Path, csv: Path, out_dir: Path, report: dict) -> None:
    cid, key, layer = spec["id"], spec["key"], spec["layer"]
    exp = aq.EXPECTED[cid]
    print(f"== {cid}", flush=True)
    con.execute(f"""
        CREATE OR REPLACE TABLE csv_raw AS
        SELECT * FROM read_csv('{csv}', header=true, sample_size=-1, auto_detect=true)""")
    n_raw = con.execute("SELECT count(*) FROM csv_raw").fetchone()[0]
    con.execute("CREATE OR REPLACE TABLE csv AS SELECT DISTINCT * FROM csv_raw")
    n_csv = con.execute("SELECT count(*) FROM csv").fetchone()[0]
    n_keys = con.execute(f"SELECT count(DISTINCT {key}) FROM csv").fetchone()[0]
    check(n_raw == exp["csv_rows"], f"{cid}: CSV has {n_raw} rows, expected {exp['csv_rows']}")
    check(n_csv == n_keys, f"{cid}: {n_csv - n_keys} CSV keys still repeat after dropping exact duplicates")

    gkey = spec["gdb_key"]
    con.execute(f"""
        CREATE OR REPLACE TABLE geom AS
        SELECT CAST({gkey} AS BIGINT) AS {key}, Shape AS shape
        FROM ST_Read('{gdb}', layer='{layer}')""")
    n_geom = con.execute("SELECT count(*) FROM geom").fetchone()[0]
    n_gkeys = con.execute(f"SELECT count(DISTINCT {key}) FROM geom").fetchone()[0]
    check(n_geom == exp["polygons"], f"{cid}: GDB layer has {n_geom} polygons, expected {exp['polygons']}")
    check(n_geom == n_gkeys, f"{cid}: GDB key {gkey} repeats")
    n_invalid = con.execute("SELECT count(*) FROM geom WHERE NOT ST_IsValid(shape)").fetchone()[0]

    # Column order and types from the CSV; *_cat / *_c to INTEGER.
    cols = [r[0] for r in con.execute("DESCRIBE csv").fetchall()]
    types = {r[0]: r[1] for r in con.execute("DESCRIBE csv").fetchall()}
    select = []
    for c in cols:
        if aq.is_category(c) and types[c] != "INTEGER":
            select.append(f"CAST(c.{c} AS INTEGER) AS {c}")
        else:
            select.append(f"c.{c}")
    join = "LEFT JOIN" if spec["keep_unmatched_polygons"] else "JOIN"
    # The key comes from the geometry side so polygons without a CSV row
    # keep it; drop the CSV copy of the key from the select list.
    select = [s for s in select if s != f"c.{key}"]
    # Put the key back where the CSV had it.
    pos = cols.index(key)
    order = select[:pos] + [f"g.{key} AS {key}"] + select[pos:]
    con.execute(f"""
        CREATE OR REPLACE TABLE out AS
        SELECT {', '.join(order)},
               ST_Multi(ST_CollectionExtract(ST_MakeValid(g.shape), 3)) AS geometry
        FROM geom g {join} csv c ON g.{key} = c.{key}""")
    n_out = con.execute("SELECT count(*) FROM out").fetchone()[0]
    n_unmatched_poly = con.execute(
        f"SELECT count(*) FROM geom WHERE {key} NOT IN (SELECT {key} FROM csv)").fetchone()[0]
    unmatched_csv = [r[0] for r in con.execute(
        f"SELECT {key} FROM csv WHERE {key} NOT IN (SELECT {key} FROM geom) ORDER BY 1").fetchall()]
    check(n_out == exp["rows"], f"{cid}: output has {n_out} rows, expected {exp['rows']}")
    check(n_unmatched_poly == exp["polygons_without_csv_row"],
          f"{cid}: {n_unmatched_poly} polygons have no CSV row, expected {exp['polygons_without_csv_row']}")
    check(unmatched_csv == exp["csv_keys_without_polygon"],
          f"{cid}: CSV keys without polygon {unmatched_csv}, expected {exp['csv_keys_without_polygon']}")
    bad = con.execute("""SELECT count(*) FROM out WHERE geometry IS NULL
                         OR NOT ST_IsValid(geometry)""").fetchone()[0]
    check(bad == 0, f"{cid}: {bad} output geometries are null or invalid after repair")
    # The GDB itself stores some polygons with no coordinates. They stay as
    # empty MULTIPOLYGONs so their attribute rows are not lost.
    empty = [r[0] for r in con.execute(
        f"SELECT {key} FROM out WHERE ST_IsEmpty(geometry) ORDER BY 1").fetchall()]
    n_src_empty = con.execute("SELECT count(*) FROM geom WHERE ST_IsEmpty(shape)").fetchone()[0]
    check(len(empty) == n_src_empty == exp["empty_polygons"],
          f"{cid}: {len(empty)} empty output geometries, {n_src_empty} empty in the GDB, "
          f"expected {exp['empty_polygons']}")

    coll_dir = out_dir / cid
    coll_dir.mkdir(parents=True, exist_ok=True)
    final = coll_dir / f"{cid}.parquet"
    # Hilbert order over the world extent, a bbox struct column, and row
    # groups of 4,096 sub-basins. DuckDB writes GeoParquet 1.0 metadata,
    # which cannot declare the bbox covering, so the build writes the 1.1
    # "geo" key itself. (gpio sort hilbert and gpio convert both ran out of
    # memory on the 231-column table.) Empty polygons sort last.
    ext = con.execute("""SELECT min(ST_XMin(geometry)), min(ST_YMin(geometry)),
                                max(ST_XMax(geometry)), max(ST_YMax(geometry))
                         FROM out WHERE NOT ST_IsEmpty(geometry)""").fetchone()
    gtypes = sorted({r[0] for r in con.execute(
        "SELECT DISTINCT ST_GeometryType(geometry)::VARCHAR FROM out").fetchall()})
    check(gtypes == ["MULTIPOLYGON"], f"{cid}: geometry types {gtypes}")
    geo = {"version": "1.1.0", "primary_column": "geometry",
           "columns": {"geometry": {
               "encoding": "WKB", "geometry_types": ["MultiPolygon"],
               "bbox": [float(v) for v in ext],
               "covering": {"bbox": {k: ["bbox", k] for k in ("xmin", "ymin", "xmax", "ymax")}}}}}
    geo_sql = json.dumps(geo).replace("'", "''")
    con.execute(f"""
        COPY (
          SELECT * EXCLUDE (geometry), ST_AsWKB(geometry) AS geometry,
                 CASE WHEN ST_IsEmpty(geometry) THEN NULL ELSE
                   struct_pack(xmin := ST_XMin(geometry), ymin := ST_YMin(geometry),
                               xmax := ST_XMax(geometry), ymax := ST_YMax(geometry)) END AS bbox
          FROM out
          ORDER BY ST_IsEmpty(geometry),
                   CASE WHEN ST_IsEmpty(geometry) THEN NULL ELSE
                     ST_Hilbert(geometry, ST_Extent(ST_MakeEnvelope(-180, -90, 180, 90))) END
        ) TO '{final}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 4096,
                        GEOPARQUET_VERSION 'NONE', KV_METADATA {{geo: '{geo_sql}'}})""")
    subprocess.run(["gpio", "check", "all", str(final)], check=True,
                   stdout=subprocess.DEVNULL)

    # Row hash, order independent, geometry normalized (automated-catalog-updates skill).
    row_hash = con.execute(f"""
        SELECT sum(hash(t)::HUGEINT)::VARCHAR || ':' || count(*)
        FROM (SELECT * EXCLUDE (bbox) REPLACE (ST_AsWKB(ST_Normalize(geometry)) AS geometry)
              FROM read_parquet('{final}')) t""").fetchone()[0]
    bbox = con.execute(f"""
        SELECT min(bbox.xmin), min(bbox.ymin), max(bbox.xmax), max(bbox.ymax)
        FROM read_parquet('{final}')""").fetchone()

    # Category profiles for the style columns, so the styles can be checked
    # against real values (the legend rule).
    profiles = {}
    for st in spec["styles"]:
        lab, cat = st["label_column"], st["category_column"]
        rows = con.execute(f"""
            SELECT {cat}, {lab}, count(*) FROM read_parquet('{final}')
            GROUP BY ALL ORDER BY 1 NULLS LAST, 2""").fetchall()
        profiles[lab] = [[c, lb, n] for c, lb, n in rows]

    # PMTiles from a column subset.
    tile_cols = aq.tile_columns(spec, cols)
    fgb = coll_dir / f"{cid}.fgb"
    if fgb.exists():
        fgb.unlink()
    con.execute(f"""
        COPY (SELECT {', '.join(tile_cols)}, geometry FROM read_parquet('{final}')
              WHERE NOT ST_IsEmpty(geometry))
        TO '{fgb}' (FORMAT gdal, DRIVER 'FlatGeobuf', SRS 'EPSG:4326')""")
    pm = coll_dir / f"{cid}.pmtiles"
    subprocess.run(["tippecanoe", "-o", str(pm), "--force", "-q", "-l", cid,
                    *aq.TIPPECANOE_ARGS, str(fgb)], check=True)
    fgb.unlink()

    report[cid] = {
        "rows": n_out,
        "csv_rows": n_raw,
        "csv_exact_duplicates_dropped": n_raw - n_csv,
        "polygons": n_geom,
        "invalid_polygons_repaired": n_invalid,
        "polygons_without_csv_row": n_unmatched_poly,
        "empty_polygons": empty,
        "csv_keys_without_polygon": unmatched_csv,
        "row_hash": row_hash,
        "bbox": [round(v, 6) for v in bbox],
        "columns": [[r[0], r[1]] for r in con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{final}')").fetchall()],
        "tile_columns": tile_cols,
        "profiles": profiles,
    }
    print(f"   {n_out} rows, {n_invalid} repaired, hash {row_hash}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", type=Path, required=True, help="work dir (holds src/ and publish/)")
    ap.add_argument("--zip", type=Path, help="use this zip instead of downloading")
    ap.add_argument("--only", default="", help="comma-separated collection ids")
    ap.add_argument("--memory", default="16GB", help="DuckDB memory limit")
    args = ap.parse_args()
    work = args.work.resolve()
    zip_path = fetch_zip(work, args.zip)
    root = extract(zip_path, work)
    gdb = find_one(root, "*.gdb")
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{args.memory}'")
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute("SET geometry_always_xy = true")
    report_path = Path(__file__).resolve().parent / "build_report.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    report["_source"] = {"zip": zip_path.name, "zip_sha256": sha256(zip_path),
                         "zip_size": zip_path.stat().st_size}
    only = {s for s in args.only.split(",") if s}
    for spec in aq.COLLECTIONS:
        if only and spec["id"] not in only:
            continue
        csv = find_one(root, spec["csv_glob"])
        build_collection(con, spec, gdb, csv, work / "publish", report)
    report_path.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(f"wrote {report_path}")


if __name__ == "__main__":
    main()
