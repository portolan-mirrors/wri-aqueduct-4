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
5. Hilbert-sort, add a bbox covering column (DuckDB), check with gpio, then
   tile a column subset to PMTiles with tippecanoe.

Guards: the row count, key uniqueness and join coverage are checked against
the numbers in tools/aqueduct.py EXPECTED, and the build stops on a mismatch.

Builds into <work>/build/ and moves the files to
<work>/publish/<collection>/<collection>.{parquet,pmtiles} only after every
requested collection passed, then writes tools/build_report.json (row counts, row hashes, bbox, columns, category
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
import tempfile
import zipfile
import zlib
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


INCOMPLETE = ".promotion-incomplete"
SOURCE_STAMP = ".source.json"


def lit(value) -> str:
    """A SQL string literal."""
    return "'" + str(value).replace("'", "''") + "'"


def q(name: str) -> str:
    """A quoted SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def valid_zip(path: Path) -> bool:
    """True when path is a readable zip whose members all pass their CRC."""
    try:
        with zipfile.ZipFile(path) as z:
            return z.testzip() is None
    except (zipfile.BadZipFile, OSError, zlib.error, EOFError, ValueError):
        return False


def fetch_zip(work: Path, given: Path | None, fresh: bool = False) -> Path:
    """The zip to build from. A given --zip is used as is and never touched.

    The cached download is reused unless `fresh` is set or it fails its CRC
    check. A new download is checked before it replaces the cache.
    """
    if given:
        if not valid_zip(given):
            raise SystemExit(f"{given} is not a valid zip")
        return given
    dest = work / "src" / Path(aq.ZIP_URL).name
    if dest.exists() and not fresh and valid_zip(dest):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    print(f"download {aq.ZIP_URL}", flush=True)
    req = urllib.request.Request(aq.ZIP_URL, headers={"User-Agent": aq.USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if not valid_zip(tmp):
        tmp.unlink()
        raise SystemExit(f"the download of {aq.ZIP_URL} is not a valid zip")
    tmp.replace(dest)
    return dest


def extract(zip_path: Path, work: Path) -> Path:
    out = work / "src" / "unzipped"
    if zip_path.resolve().is_relative_to(out.resolve()):
        raise SystemExit(f"{zip_path} is inside the extraction directory {out}; move it out")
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


def table_hash(con, path: Path) -> str:
    """Order-independent hash of a built GeoParquet's rows, geometry normalized
    (automated-catalog-updates skill). Two files with the same rows hash the
    same even if their bytes differ. tools/sync.py uses it too."""
    return con.execute(f"""
        SELECT sum(hash(t)::HUGEINT)::VARCHAR || ':' || count(*)
        FROM (SELECT * EXCLUDE (bbox) REPLACE (ST_AsWKB(ST_Normalize(geometry)) AS geometry)
              FROM read_parquet({lit(path)})) t""").fetchone()[0]


def connect(memory: str = "16GB"):
    con = duckdb.connect()
    con.execute(f"SET memory_limit={lit(memory)}")
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute("SET geometry_always_xy = true")
    return con


def label_category(col: str) -> str | None:
    """The category column that a label column names, if it is one."""
    if col.endswith("_label"):
        return col[: -len("_label")] + "_cat"
    if col.endswith("_x_l"):
        return col[: -len("_l")] + "_c"
    return None


def build_collection(con, spec: dict, gdb: Path, csv: Path, out_dir: Path, report: dict,
                     exp: dict | None = None, tiles: bool = True) -> None:
    """Build one collection into out_dir/<id>/. `exp` overrides the release
    guards and `tiles=False` skips gpio and tippecanoe (both for the tests)."""
    cid, key, layer = spec["id"], spec["key"], spec["layer"]
    exp = exp or aq.EXPECTED[cid]
    k = q(key)
    print(f"== {cid}", flush=True)
    con.execute(f"""
        CREATE OR REPLACE TABLE csv_raw AS
        SELECT * FROM read_csv({lit(csv)}, header=true, sample_size=-1, auto_detect=true)""")
    n_raw = con.execute("SELECT count(*) FROM csv_raw").fetchone()[0]
    con.execute("CREATE OR REPLACE TABLE csv AS SELECT DISTINCT * FROM csv_raw")
    n_csv = con.execute("SELECT count(*) FROM csv").fetchone()[0]
    n_keys = con.execute(f"SELECT count(DISTINCT {k}) FROM csv").fetchone()[0]
    dup_keys = [r[0] for r in con.execute(
        f"SELECT {k} FROM csv_raw GROUP BY ALL HAVING count(*) > 1 ORDER BY 1").fetchall()]
    check(n_raw == exp["csv_rows"], f"{cid}: CSV has {n_raw} rows, expected {exp['csv_rows']}")
    check(n_csv == n_keys, f"{cid}: {n_csv - n_keys} CSV keys still repeat after dropping exact duplicates")

    gkey = spec["gdb_key"]
    con.execute(f"""
        CREATE OR REPLACE TABLE geom AS
        SELECT CAST({q(gkey)} AS BIGINT) AS {k}, Shape AS shape
        FROM ST_Read({lit(gdb)}, layer={lit(layer)})""")
    n_geom = con.execute("SELECT count(*) FROM geom").fetchone()[0]
    n_gkeys = con.execute(f"SELECT count(DISTINCT {k}) FROM geom").fetchone()[0]
    check(n_geom == exp["polygons"], f"{cid}: GDB layer has {n_geom} polygons, expected {exp['polygons']}")
    check(n_geom == n_gkeys, f"{cid}: GDB key {gkey} repeats")
    n_invalid = con.execute("SELECT count(*) FROM geom WHERE NOT ST_IsValid(shape)").fetchone()[0]

    # Column order and types from the CSV; *_cat / *_c to INTEGER.
    cols = [r[0] for r in con.execute("DESCRIBE csv").fetchall()]
    types = {r[0]: r[1] for r in con.execute("DESCRIBE csv").fetchall()}
    select = []
    for c in cols:
        if aq.is_category(c) and types[c] != "INTEGER":
            select.append(f"CAST(c.{q(c)} AS INTEGER) AS {q(c)}")
        else:
            select.append(f"c.{q(c)}")
    join = "LEFT JOIN" if spec["keep_unmatched_polygons"] else "JOIN"
    # The key comes from the geometry side so polygons without a CSV row
    # keep it; drop the CSV copy of the key from the select list.
    select = [s for s in select if s != f"c.{k}"]
    # Put the key back where the CSV had it.
    pos = cols.index(key)
    order = select[:pos] + [f"g.{k} AS {k}"] + select[pos:]
    con.execute(f"""
        CREATE OR REPLACE TABLE out AS
        SELECT {', '.join(order)},
               ST_Multi(ST_CollectionExtract(ST_MakeValid(g.shape), 3)) AS geometry
        FROM geom g {join} csv c ON g.{k} = c.{k}""")
    n_out = con.execute("SELECT count(*) FROM out").fetchone()[0]
    n_unmatched_poly = con.execute(
        f"SELECT count(*) FROM geom WHERE {k} NOT IN (SELECT {k} FROM csv)").fetchone()[0]
    unmatched_csv = [r[0] for r in con.execute(
        f"SELECT {k} FROM csv WHERE {k} NOT IN (SELECT {k} FROM geom) ORDER BY 1").fetchall()]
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
        f"SELECT {k} FROM out WHERE ST_IsEmpty(geometry) ORDER BY 1").fetchall()]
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
    geo_sql = lit(json.dumps(geo))
    con.execute(f"""
        COPY (
          SELECT * EXCLUDE (geometry), ST_AsWKB(geometry) AS geometry,
                 CASE WHEN ST_IsEmpty(geometry) THEN NULL ELSE
                   struct_pack(xmin := ST_XMin(geometry), ymin := ST_YMin(geometry),
                               xmax := ST_XMax(geometry), ymax := ST_YMax(geometry)) END AS bbox
          FROM out
          ORDER BY ST_IsEmpty(geometry),
                   CASE WHEN ST_IsEmpty(geometry) THEN NULL ELSE
                     ST_Hilbert(geometry, ST_Extent(ST_MakeEnvelope(-180, -90, 180, 90))) END,
                   {k}
        ) TO {lit(final)} (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 4096,
                        GEOPARQUET_VERSION 'NONE', KV_METADATA {{geo: {geo_sql}}})""")
    if tiles:
        subprocess.run(["gpio", "check", "all", str(final)], check=True,
                       stdout=subprocess.DEVNULL)

    row_hash = table_hash(con, final)
    bbox = con.execute(f"""
        SELECT min(bbox.xmin), min(bbox.ymin), max(bbox.xmax), max(bbox.ymax)
        FROM read_parquet({lit(final)})""").fetchone()

    # Category profiles for the style columns, so the styles can be checked
    # against real values (the legend rule).
    def profile(cat: str | None, lab: str) -> list:
        catsql = q(cat) if cat else "NULL::INTEGER"
        rows = con.execute(f"""
            SELECT {catsql}, {q(lab)}, count(*) FROM read_parquet({lit(final)})
            GROUP BY ALL ORDER BY 1 NULLS LAST, 2""").fetchall()
        return [[c, lb, n] for c, lb, n in rows]

    profiles = {st["label_column"]: profile(st["category_column"], st["label_column"])
                for st in spec["styles"]}
    # Every label column with its category column, so the column descriptions
    # quote the categories each indicator really has.
    # Labels with no category column (future supply and demand) get a null category.
    labels = {c: profile(label_category(c) if label_category(c) in cols else None, c)
              for c in cols if label_category(c)}
    # How often each numeric column holds WRI's undocumented 9999.
    num = [c for c, t in types.items() if t in ("DOUBLE", "BIGINT", "INTEGER")
           and (c.endswith("_raw") or c.endswith("_x_r"))]
    n9999 = con.execute("SELECT " + ", ".join(
        f"count(*) FILTER (WHERE {q(c)} = 9999)" for c in num) +
        f" FROM read_parquet({lit(final)})").fetchone() if num else []
    sentinel_9999 = {c: n for c, n in zip(num, n9999) if n}
    # The docs say WRI's 9999 occurs only in category 4; hold the release to it.
    for c in sentinel_9999:
        cat = (c[: -len("_raw")] + "_cat" if c.endswith("_raw") else
               c[: -len("_r")] + "_c" if c.endswith("_x_r") else None)
        check(cat in cols, f"{cid}: 9999 in {c}, which has no category column")
        bad9 = con.execute(f"SELECT count(*) FROM read_parquet({lit(final)}) "
                           f"WHERE {q(c)} = 9999 AND {q(cat)} IS DISTINCT FROM 4").fetchone()[0]
        check(bad9 == 0, f"{cid}: {bad9} rows have 9999 in {c} outside category 4")

    tile_cols = aq.tile_columns(spec, cols)
    report[cid] = {
        "rows": n_out,
        "csv_rows": n_raw,
        "csv_exact_duplicates_dropped": n_raw - n_csv,
        "csv_duplicate_keys": dup_keys,
        "polygons": n_geom,
        "invalid_polygons_repaired": n_invalid,
        "polygons_without_csv_row": n_unmatched_poly,
        "empty_polygons": empty,
        "csv_keys_without_polygon": unmatched_csv,
        "row_hash": row_hash,
        "bbox": [round(v, 6) for v in bbox],
        "columns": [[r[0], r[1]] for r in con.execute(
            f"DESCRIBE SELECT * FROM read_parquet({lit(final)})").fetchall()],
        "tile_columns": tile_cols,
        "profiles": profiles,
        "labels": labels,
        "sentinel_9999": sentinel_9999,
    }
    print(f"   {n_out} rows, {n_invalid} repaired, hash {row_hash}", flush=True)
    if not tiles:
        return

    # PMTiles from a column subset.
    fgb = coll_dir / f"{cid}.fgb"
    if fgb.exists():
        fgb.unlink()
    con.execute(f"""
        COPY (SELECT {', '.join(q(c) for c in tile_cols)}, geometry
              FROM read_parquet({lit(final)}) WHERE NOT ST_IsEmpty(geometry))
        TO {lit(fgb)} (FORMAT gdal, DRIVER 'FlatGeobuf', SRS 'EPSG:4326')""")
    pm = coll_dir / f"{cid}.pmtiles"
    subprocess.run(["tippecanoe", "-o", str(pm), "--force", "-q", "-l", cid,
                    *aq.TIPPECANOE_ARGS, str(fgb)], check=True)
    fgb.unlink()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", type=Path, required=True, help="work dir (holds src/ and publish/)")
    ap.add_argument("--zip", type=Path, help="use this zip instead of downloading")
    ap.add_argument("--only", default="", help="comma-separated collection ids")
    ap.add_argument("--memory", default="16GB", help="DuckDB memory limit")
    ap.add_argument("--fresh", action="store_true",
                    help="download the zip again even if a valid copy is cached")
    args = ap.parse_args()
    work = args.work.resolve()
    ids = [s["id"] for s in aq.COLLECTIONS]
    only = [s for s in args.only.split(",") if s]
    unknown = sorted(set(only) - set(ids))
    if unknown:
        raise SystemExit(f"unknown collection id(s) {unknown}; known: {ids}")
    zip_path = fetch_zip(work, args.zip, args.fresh)
    root = extract(zip_path, work)
    gdb = find_one(root, "*.gdb")
    con = connect(args.memory)
    report_path = Path(__file__).resolve().parent / "build_report.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    source = {"zip": zip_path.name, "zip_sha256": sha256(zip_path),
              "zip_size": zip_path.stat().st_size}
    publish = work / "publish"
    marker = publish / INCOMPLETE
    stamp = publish / SOURCE_STAMP
    on_disk = json.loads(stamp.read_text()).get("zip_sha256") if stamp.exists() else None
    # A partial build must come from the zip the other collections, in the
    # report and on disk, came from; an interrupted promotion needs a full build.
    if only and set(only) != set(ids):
        if marker.exists():
            raise SystemExit(f"{marker} exists: a promotion was interrupted; rebuild all collections")
        for what, digest in (("the report", report.get("_source", {}).get("zip_sha256")),
                             (str(publish), on_disk)):
            if digest != source["zip_sha256"]:
                raise SystemExit(f"--only needs the zip {what} was built from ({digest}); "
                                 "rebuild all collections")
    # A fresh, private staging directory: never one that may hold other files.
    staging = Path(tempfile.mkdtemp(prefix=".build-", dir=work))
    new = {}
    try:
        for spec in aq.COLLECTIONS:
            if only and spec["id"] not in only:
                continue
            csv = find_one(root, spec["csv_glob"])
            build_collection(con, spec, gdb, csv, staging, new)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    # Every requested collection passed: promote the files and the report
    # together. The marker stays until both are in place, and tools/upload_data.py
    # and partial builds refuse a publish dir that carries it.
    report.update(new)
    report["_source"] = source
    tmp_report = report_path.with_suffix(".json.tmp")
    try:
        tmp_report.write_text(json.dumps(report, indent=1, default=str) + "\n")
        publish.mkdir(parents=True, exist_ok=True)
        marker.write_text(source["zip_sha256"] + "\n")
        for cid in new:
            dest = publish / cid
            dest.mkdir(parents=True, exist_ok=True)
            for f in (staging / cid).iterdir():
                f.replace(dest / f.name)
        tmp_report.replace(report_path)
        stamp.write_text(json.dumps(source) + "\n")
        marker.unlink()
    finally:
        # The marker, if still there, tells the next run what happened.
        shutil.rmtree(staging, ignore_errors=True)
        tmp_report.unlink(missing_ok=True)
    print(f"wrote {report_path}")


if __name__ == "__main__":
    main()
