#!/usr/bin/env python3
"""Layout, item-mirror and style gates for every collection.

1. Each collection here holds one GeoParquet file, so it MUST expose it as a
   collection-level `data` asset with no items (PORTO-CORE-017). A collection
   that gains item links MUST also publish an `items.parquet` stac-geoparquet
   mirror with role `collection-mirror` (PORTO-FMT-040, PORTO-FMT-041); the
   test fails if one is missing.
2. Each collection has a PMTiles link with layers, exactly one default style,
   and a thumbnail.
3. The style assets are exactly the styles in tools/aqueduct.py, with the
   default role where it says so, and every `match` label in every style
   reached through its asset occurs in the column it reads, measured
   by tools/build_data.py (tools/build_report.json), and every populated label
   has a branch (the legend rule).
4. The style's label column is in the PMTiles column list.

    python3 tests/test_layout.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import aqueduct as aq  # noqa: E402

failures = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


report = json.loads((ROOT / "tools" / "build_report.json").read_text())
root = json.loads((ROOT / "catalog" / "catalog.json").read_text())
children = [(ROOT / "catalog" / link["href"]).resolve()
            for link in root["links"] if link["rel"] == "child"]
expected = [(ROOT / "catalog" / s["id"] / "collection.json").resolve() for s in aq.COLLECTIONS]
if sorted(children) != sorted(expected) or len(set(children)) != len(children):
    fail(f"root child links {children} are not exactly {expected}")

for spec in aq.COLLECTIONS:
    cid = spec["id"]
    # The collection as the root catalog reaches it.
    path = next((c for c in children if c.parent.name == cid), None)
    if path is None or not path.exists():
        fail(f"{cid}: no collection.json reachable from the root catalog")
        continue
    coll = json.loads(path.read_text())
    if coll.get("id") != cid:
        fail(f"{path}: id {coll.get('id')!r}, expected {cid!r}")
    assets = coll["assets"]
    items = [link for link in coll["links"] if link["rel"] == "item"]
    data = [k for k, a in assets.items() if "data" in a.get("roles", [])]
    if items:
        mirror = [a for a in assets.values() if "collection-mirror" in a.get("roles", [])
                  and a["href"].endswith("items.parquet")]
        if not mirror:
            fail(f"{cid}: has {len(items)} items but no items.parquet collection-mirror asset")
    elif data != ["data"]:
        fail(f"{cid}: single-file collection needs exactly one collection-level data asset, has {data}")
    for sub in (ROOT / "catalog" / cid).iterdir():
        if sub.is_dir() and sub.name not in ("styles",) and any(sub.glob("*.json")):
            fail(f"{cid}: unexpected item directory {sub.name}")

    pm = [link for link in coll["links"] if link["rel"] == "pmtiles"]
    if len(pm) != 1 or not pm[0].get("pmtiles:layers"):
        fail(f"{cid}: needs one pmtiles link with pmtiles:layers")
    defaults = [k for k, a in assets.items() if {"style", "default"} <= set(a.get("roles", []))]
    if len(defaults) != 1:
        fail(f"{cid}: {len(defaults)} default styles")
    if "thumbnail" not in assets:
        fail(f"{cid}: no thumbnail asset")

    rep = report[cid]
    styles = {k: a for k, a in assets.items() if "style" in a.get("roles", [])}
    want = {f"style-{st['id']}" for st in spec["styles"]}
    if set(styles) != want:
        fail(f"{cid}: style assets {sorted(styles)}, expected {sorted(want)}")
    for st in spec["styles"]:
        asset = styles.get(f"style-{st['id']}")
        if asset is None:
            continue
        if asset["href"] != f"./styles/{st['id']}.json":
            fail(f"{cid}/{st['id']}: style asset href {asset['href']}")
        if ("default" in asset["roles"]) != bool(st["default"]):
            fail(f"{cid}/{st['id']}: default role does not match tools/aqueduct.py")
        style = json.loads((path.parent / asset["href"]).read_text())
        fill = next(layer for layer in style["layers"] if layer["type"] == "fill")
        expr = fill["paint"]["fill-color"]
        if expr[0] != "match" or expr[1] != ["get", st["label_column"]]:
            fail(f"{cid}/{st['id']}: fill-color is not a match on {st['label_column']}")
            continue
        labels = set(expr[2:-1:2])
        present = {lb for _c, lb, _n in rep["profiles"][st["label_column"]] if lb is not None}
        for lb in sorted(labels - present):
            fail(f"{cid}/{st['id']}: legend lists {lb!r}, which the data does not have")
        for lb in sorted(present - labels):
            fail(f"{cid}/{st['id']}: populated label {lb!r} has no colour")
        if st["label_column"] not in rep["tile_columns"]:
            fail(f"{cid}/{st['id']}: {st['label_column']} is not in the PMTiles")
        src = style["sources"][cid]["url"]
        if src != f"pmtiles://../{cid}.pmtiles":
            fail(f"{cid}/{st['id']}: source url {src}")
    print(f"ok    {cid}")

if failures:
    raise SystemExit(1)
print("layout, item-mirror and style gates passed")
