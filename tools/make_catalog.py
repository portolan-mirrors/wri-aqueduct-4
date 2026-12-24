#!/usr/bin/env python3
"""Write the STAC metadata, styles and READMEs under catalog/.

    python3 tools/make_catalog.py [--data-dir ../wri-aqueduct-4-work/publish]

Inputs:
  tools/aqueduct.py           collection specs, styles, palettes
  tools/upstream.json         what the last sync saw upstream (ETag, dates)
  tools/build_report.json     what the last build measured (rows, hashes,
                              bbox, columns, category profiles)
  <data-dir>/<id>/<id>.*      the built files, for file:size and checksums.
                              Without --data-dir the sizes and checksums
                              already in collection.json are kept.

Generated, never hand-edited: catalog.json, every collection.json, every
styles/*.json and every README.md. The AGENTS.md files are hand-written and
this script never touches them. Running it twice changes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aqueduct as aq  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
SLUG = "wri-aqueduct-4"
PUBLIC = f"https://data.source.coop/portolan-mirrors/{SLUG}"
HOSTING = f"https://source.coop/portolan-mirrors/{SLUG}"
REPO = f"https://github.com/portolan-mirrors/{SLUG}"
BROWSER = "https://browser.portolan-sdi.org/#/external/"
CONTACT = "nissim@radiant.earth"
SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
EXT = [SCHEMA,
       "https://stac-extensions.github.io/file/v2.1.0/schema.json",
       "https://stac-extensions.github.io/table/v1.2.0/schema.json",
       "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"]
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
CITATION = ("Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, "
            "and R. Van Beek. 2023. \u201cAqueduct 4.0: Updated decision-relevant global water "
            "risk indicators.\u201d Technical Note. Washington, DC: World Resources Institute. "
            "Available online at: doi.org/10.46830/writn.23.00061.")
ATTRIBUTION = "World Resources Institute (WRI), Aqueduct 4.0"

PROVIDERS = [
    {"name": "World Resources Institute (WRI)",
     "description": "Produces Aqueduct and publishes the Aqueduct 4.0 water risk data download.",
     "roles": ["producer", "licensor"],
     "url": "https://www.wri.org/aqueduct"},
    {"name": "Portolan Mirrors",
     "description": "Converts the Aqueduct 4.0 download to GeoParquet and PMTiles, writes the "
                    "documentation and map styles, and hosts the mirror on Source Cooperative. "
                    "Values are copied unchanged; see the processing notes.",
     "roles": ["processor", "host"],
     "url": REPO,
     "email": CONTACT},
]

# --- indicator dictionary --------------------------------------------------
# Names, groups and Aqueduct versions are quoted from WRI's data dictionary
# (aq.DICTIONARY_URL). Units and raw-value meanings come from the technical
# note (aq.TECH_NOTE_DOI), section "Indicators"; sentinel values were
# measured from the data (see AGENTS.md for the queries).
INDICATORS = {
    "bws": ("Baseline water stress", "Physical risk quantity", "Aqueduct 4.0",
            "ratio of total water demand (gross withdrawal) to available renewable surface and "
            "groundwater supply, as a fraction (0.4 = 40%). 1 marks arid and low water use "
            "sub-basins (category -1)"),
    "bwd": ("Baseline water depletion", "Physical risk quantity", "Aqueduct 4.0",
            "ratio of total water consumption to available blue water, as a fraction. 1 marks "
            "arid and low water use sub-basins (category -1)"),
    "iav": ("Interannual variability", "Physical risk quantity", "Aqueduct 4.0",
            "coefficient of variation (standard deviation divided by mean) of available water "
            "between years, unitless"),
    "sev": ("Seasonal variability", "Physical risk quantity", "Aqueduct 4.0",
            "coefficient of variation of the average available water of the 12 months within "
            "a year, unitless"),
    "gtd": ("Groundwater table decline", "Physical risk quantity", "Aqueduct 3.0",
            "average decline of the groundwater table, 1990-2014, in cm/year (negative = "
            "rising). Where the trend is not significant, score and category are -9999 with "
            "label 'Insignificant Trend' and the raw column holds either the "
            "measured trend or -9999"),
    "rfr": ("Riverine flood risk", "Physical risk quantity", "Aqueduct 3.0",
            "share of the population expected to be affected by riverine flooding in an "
            "average year, as a fraction (0.01 = 1 in 100), accounting for flood protection"),
    "cfr": ("Coastal flood risk", "Physical risk quantity", "Aqueduct 3.0",
            "share of the population expected to be affected by coastal flooding in an average "
            "year, as a fraction. 0 with label 'No Risk' (category -1) where there is no "
            "coastal flood hazard"),
    "drr": ("Drought risk", "Physical risk quantity", "Aqueduct 3.0",
            "drought risk index from 0 to 1 (hazard x exposure x vulnerability, after Carrao "
            "et al. 2016, period 2000-2014)"),
    "ucw": ("Untreated connected wastewater", "Physical risk quality", "Aqueduct 3.0",
            "share of domestic wastewater that is connected to a sewerage system and not "
            "treated to at least primary level, as a fraction. -1 with label 'No to Low "
            "Wastewater Collected' (category -1)"),
    "cep": ("Coastal eutrophication potential", "Physical risk quality", "Aqueduct 3.0",
            "indicator of coastal eutrophication potential (ICEP) in kg C-equivalent per km2 "
            "per day; above 0 means nitrogen or phosphorus in excess of silica"),
    "udw": ("Unimproved/no drinking water", "Regulatory and reputational risk", "Aqueduct 3.0",
            "share of the population using unimproved or surface drinking water, as a fraction"),
    "usa": ("Unimproved/no sanitation", "Regulatory and reputational risk", "Aqueduct 3.0",
            "share of the population using unimproved sanitation or open defecation, as a "
            "fraction"),
    "rri": ("Peak RepRisk country ESG risk index", "Regulatory and reputational risk",
            "Aqueduct 3.0",
            "peak RepRisk country ESG risk index for the country, from 0 to 100"),
}
WEIGHTS = {"def": "Default", "agr": "Agriculture", "che": "Chemicals",
           "con": "Construction Materials", "elp": "Electric Power", "fnb": "Food & Beverage",
           "min": "Mining", "ong": "Oil & Gas", "smc": "Semiconductor", "tex": "Textile"}
GROUPS = {"qan": "physical risk quantity", "qal": "physical risk quality",
          "rrr": "regulatory and reputational risk", "tot": "overall water risk"}
SCENARIOS = {"bau": ("business as usual", "SSP3-7.0"), "opt": ("optimistic", "SSP1-2.6"),
             "pes": ("pessimistic", "SSP5-8.5")}
YEARS = {"30": ("2030", "2015-2045"), "50": ("2050", "2035-2065"), "80": ("2080", "2065-2095")}
FUTURE_IND = {
    "ba": ("Available blue water", "cm/year: renewable supply with upstream consumption removed"),
    "ww": ("Gross water demand", "cm/year: gross withdrawal of all four sectors"),
    "ws": ("Water stress", "ratio of gross demand to available blue water, as a fraction; 1 "
                           "marks arid and low water use (category -1)"),
    "wd": ("Water depletion", "ratio of consumption to available blue water, as a fraction; 1 "
                              "marks arid and low water use (category -1)"),
    "iv": ("Interannual variability", "coefficient of variation between years, unitless"),
    "sv": ("Seasonal variability", "coefficient of variation within a year, unitless"),
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
NO_DATA_LABELS = {"No Data", "No data"}


def label_column(col: str) -> str | None:
    """The label column paired with a raw, score or category column."""
    m = re.fullmatch(r"(.+)_(raw|score|cat|label)", col)
    if m:
        return f"{m[1]}_label"
    m = re.fullmatch(r"(.+_x)_(r|s|c|l)", col)
    if m:
        return f"{m[1]}_l"
    return None


def categories(prof: list) -> str:
    """'0 = Low (<10%); ...' from a measured (category, label, count) profile."""
    parts = [f"{c} = '{lb}'" for c, lb, _ in prof if c is not None]
    text = "; ".join(parts) + "."
    if any(c is None for c, _, _ in prof):
        text += " Null where WRI's table has no value for the polygon."
    return text


def sentinels(prof: list, kind: str) -> str:
    """What the special values mean in one indicator family, from the data."""
    neg = {c: lb for c, lb, _ in prof if c is not None and c < 0}
    nulls = any(c is None for c, _, _ in prof)
    out = []
    if -9999 in neg:
        if neg[-9999] in NO_DATA_LABELS:
            out.append("-9999 is no data")
        else:
            out.append(f"-9999 marks category -9999, '{neg[-9999]}', which is a result, not "
                       "missing data")
    if -1 in neg and kind == "score":
        out.append(f"the score of category -1 ('{neg[-1]}') is a placeholder, not a score")
    if nulls:
        out.append("null where WRI's table has no value for the polygon")
    text = "; ".join(out) + "." if out else ""
    return text[:1].upper() + text[1:]


def type_desc(kind: str, prof: list) -> str:
    if kind == "cat":
        return ("Category, cast from WRI's DOUBLE to INTEGER with values unchanged. Values in "
                "the data: " + categories(prof))
    if kind == "label":
        return ("Category label as WRI writes it, with its thresholds; see the matching "
                "category column for the values in the data.")
    if kind == "score":
        return ("Score from 0 to 5, linear within each category (0-1 is category 0, 4-5 is "
                "category 4). " + sentinels(prof, "score")).strip()
    return sentinels(prof, "raw")


def describe(col: str, labels: dict, n9999: dict | None = None) -> str:
    prof = labels.get(label_column(col) or "", [])
    n9999 = n9999 or {}
    ident = {
        "string_id": "Unique key of the geometry: `<pfaf_id>-<gid_1>-<aqid>`. Where a part is "
                     "missing, `string_id` spells it `None` (the `gid_1` column holds the string "
                     "'-9999' and `aqid` -9999 there). The geometry is the union of a "
                     "hydrological sub-basin, a province and a groundwater aquifer.",
        "aq30_id": "Unique numeric key of the geometry. Join key to WRI's own files.",
        "pfaf_id": "Six-digit Pfafstetter code of the HydroBASINS level 6 sub-basin. Join key "
                   "between the three collections. -9999 in baseline-annual for pieces outside "
                   "every sub-basin (mostly Antarctica).",
        "gid_1": "GADM level-1 (province) id: ISO 3166-1 alpha-3 code then numbers, for "
                 "example `EGY.11_1`. The string '-9999' where the polygon is outside any "
                 "province.",
        "aqid": "WHYMAP groundwater aquifer id. -9999 where the polygon is outside any aquifer.",
        "gid_0": "ISO 3166-1 alpha-3 country code from GADM. Null outside any country.",
        "name_0": "Country or territory name from GADM. Null outside any country.",
        "name_1": "Province (GADM level 1) name.",
        "area_km2": "Area of the geometry in km2, as WRI computed it.",
        "fid": "WRI's feature id in the future projections table. Not a join key.",
        "geometry": "Polygon in OGC:CRS84 (longitude, latitude). Repaired with ST_MakeValid "
                    "where the source polygon was invalid.",
        "bbox": "Bounding box of `geometry` (GeoParquet 1.1 covering). Null for an empty "
                "polygon.",
    }
    if col in ident:
        return ("Derived. " if col == "bbox" else "Source column. ") + ident[col]

    def raw_desc(unit: str) -> str:
        extra = ""
        if n9999.get(col):
            extra = (f" 9999 in {n9999[col]:,} rows, all category 4 in this release; WRI does "
                     "not document it, so exclude it before averaging.")
        return f"Raw value. Unit: {unit}. {type_desc('raw', prof)}{extra}".strip()

    m = re.fullmatch(r"(bws|bwd|iav|sev|gtd|rfr|cfr|drr|ucw|cep|udw|usa|rri)_(raw|score|cat|label)", col)
    if m:
        name, group, ver, raw = INDICATORS[m[1]]
        d = f"{name} ({group}, last updated in {ver})."
        return f"{d} {raw_desc(raw) if m[2] == 'raw' else type_desc(m[2], prof)}"
    m = re.fullmatch(r"(bws|bwd|iav)_(\d\d)_(raw|score|cat|label)", col)
    if m:
        name, _, _, raw = INDICATORS[m[1]]
        d = f"{name} in {MONTHS[int(m[2]) - 1]}, baseline 1979-2019."
        return f"{d} {raw_desc(raw) if m[3] == 'raw' else type_desc(m[3], prof)}"
    m = re.fullmatch(r"w_awr_(\w{3})_(qan|qal|rrr|tot)_(raw|score|cat|label|weight_fraction)", col)
    if m:
        w, g, t = WEIGHTS[m[1]], GROUPS[m[2]], m[3]
        d = f"Grouped water risk, {g}, {w} industry weighting."
        if t == "raw":
            return d + " Raw weighted composite of the indicator scores, 0 to 5. " + \
                type_desc("raw", prof)
        if t == "score":
            return d + (" Score 0 to 5 after WRI's quantile linear interpolation of the raw "
                        "composite. ") + sentinels(prof, "score")
        if t == "weight_fraction":
            return d + (" Fraction (0 to 1) of the total weight that indicators with data "
                        "contribute; below 1 where some indicators have no data.")
        return f"{d} {type_desc(t, prof)}"
    m = re.fullmatch(r"(bau|opt|pes)(30|50|80)_(ba|ww|ws|wd|iv|sv)_x_(r|s|c|l)", col)
    if m:
        sc, ssp = SCENARIOS[m[1]]
        yr, per = YEARS[m[2]]
        name, unit = FUTURE_IND[m[3]]
        d = (f"{name}, {yr} ({per}), {sc} scenario ({ssp}), median of five CMIP6 climate "
             f"models.")
        t = {"r": "raw", "s": "score", "c": "cat", "l": "label"}[m[4]]
        if t == "raw":
            if not prof:  # supply and demand have no categories
                return f"{d} Raw value. Unit: {unit}. Null where WRI's table has no value."
            return f"{d} {raw_desc(unit)}"
        if t == "label" and m[3] in ("ba", "ww"):
            return f"{d} Label as WRI writes it."
        return f"{d} {type_desc(t, prof)}"
    raise SystemExit(f"no description for column {col}")


TYPE_MAP = {"VARCHAR": "string", "BIGINT": "int64", "INTEGER": "int32", "DOUBLE": "float64",
            "BLOB": "binary", "GEOMETRY": "geometry"}


def col_type(t: str) -> str:
    if t.startswith("STRUCT"):
        return "struct"
    if t.startswith("GEOMETRY"):
        return "geometry"
    return TYPE_MAP[t]


# --- helpers -----------------------------------------------------------------
def multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def file_info(path: Path) -> dict:
    return {"file:size": path.stat().st_size, "file:checksum": multihash(path)}


def browser(url: str) -> str:
    return BROWSER + url.removeprefix("https://")


def nav_links(json_url: str, title: str) -> list[dict]:
    return [
        {"rel": "alternate", "href": browser(json_url), "type": "text/html",
         "title": f"{title} in the Portolan data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": REPO + "/issues", "type": "text/html", "title": "Issue tracker"},
        {"rel": "about", "href": HOSTING, "type": "text/html",
         "title": "Hosting page on Source Cooperative"},
    ]


def nav_line(json_url: str) -> str:
    return (f"[Open in data browser]({browser(json_url)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({HOSTING})")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def write_text(path: Path, text: str) -> None:
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


# --- styles ------------------------------------------------------------------
def build_style(spec: dict, st: dict, profile: list) -> dict:
    """A MapLibre style: one `match` branch per label the data has."""
    cid = spec["id"]
    pal = aq.PALETTES[st["palette"]]
    match = ["match", ["get", st["label_column"]]]
    for cat, label, _n in profile:
        if label is None:
            continue
        color = pal.get(cat) or aq.SPECIAL.get(cat)
        if color is None:
            raise SystemExit(f"{cid}/{st['id']}: no colour for category {cat}")
        match += [label, color]
    match.append(aq.FALLBACK)
    return {
        "version": 8,
        "name": f"Aqueduct 4.0 {cid}: {st['title']}",
        "metadata": {"portolan:collection": cid, "description": st["description"]},
        "sources": {cid: {"type": "vector", "url": f"pmtiles://../{cid}.pmtiles",
                          "attribution": f"{ATTRIBUTION}, CC BY 4.0"}},
        "layers": [
            {"id": st["id"], "type": "fill", "source": cid, "source-layer": cid,
             "paint": {"fill-color": match, "fill-opacity": 0.85}},
            {"id": f"{st['id']}-outline", "type": "line", "source": cid, "source-layer": cid,
             "minzoom": 5,
             "paint": {"line-color": "rgba(60,60,60,0.35)", "line-width": 0.3}},
        ],
    }


# --- per-collection text -------------------------------------------------------
TEXT = {
    "baseline-annual": {
        "title": "Aqueduct 4.0 baseline annual water risk",
        "what": ("the 13 baseline water risk indicators and the grouped and overall water risk "
                 "scores for 10 industry weighting schemes, at annual time step, for the "
                 "current baseline (1979-2019)"),
        "unit": ("the union of a HydroBASINS level 6 sub-basin, a GADM level-1 province and a "
                 "WHYMAP groundwater aquifer, so one sub-basin is split wherever a province or "
                 "aquifer boundary crosses it"),
        "temporal": ["1979-01-01T00:00:00Z", "2019-12-31T23:59:59Z"],
        "keywords": ["baseline", "annual", "water stress", "flood risk", "drought risk",
                     "groundwater", "water quality"],
    },
    "baseline-monthly": {
        "title": "Aqueduct 4.0 baseline monthly water risk",
        "what": ("baseline water stress, water depletion and interannual variability for each "
                 "of the 12 months, for the current baseline (1979-2019)"),
        "unit": "a HydroBASINS level 6 sub-basin, keyed by its Pfafstetter code `pfaf_id`",
        "temporal": ["1979-01-01T00:00:00Z", "2019-12-31T23:59:59Z"],
        "keywords": ["baseline", "monthly", "water stress", "water depletion", "seasonality"],
    },
    "future-annual": {
        "title": "Aqueduct 4.0 future annual water risk projections",
        "what": ("projected available blue water, gross water demand, water stress, water "
                 "depletion, interannual variability and seasonal variability for 2030, 2050 "
                 "and 2080 under three CMIP6 scenarios (optimistic SSP1-2.6, business as usual "
                 "SSP3-7.0, pessimistic SSP5-8.5), each the median of five climate models"),
        "unit": "a HydroBASINS level 6 sub-basin, keyed by its Pfafstetter code `pfaf_id`",
        "temporal": ["2015-01-01T00:00:00Z", "2095-12-31T23:59:59Z"],
        "keywords": ["future", "projections", "CMIP6", "SSP", "climate change", "water stress"],
    },
}
COMMON_KEYWORDS = ["Aqueduct", "WRI", "water risk", "HydroBASINS", "sub-basin", "global",
                   "license:open"]


def processing_notes(cid: str, rep: dict) -> str:
    r = rep[cid]
    src = r.get("source", rep["_source"])
    n = [f"Built by [tools/build_data.py]({REPO}/blob/main/tools/build_data.py) from "
         f"`{src['zip']}` (sha256 `{src['zip_sha256']}`)."]
    n.append(f"Polygons from layer `{next(s['layer'] for s in aq.COLLECTIONS if s['id'] == cid)}` "
             "of the FileGDB in the zip, attributes from the CSV of the same name (WRI's table of "
             "record), joined on "
             f"`{next(s['key'] for s in aq.COLLECTIONS if s['id'] == cid)}`.")
    if r["csv_exact_duplicates_dropped"]:
        d = r["csv_exact_duplicates_dropped"]
        keys = ", ".join(str(k) for k in r.get("csv_duplicate_keys", []))
        n.append(f"The CSV repeats {d} row{'s' if d != 1 else ''} exactly"
                 + (f" (key {keys})" if keys else "") + "; one copy of each is kept.")
    if r["polygons_without_csv_row"]:
        n.append(f"{r['polygons_without_csv_row']} sub-basin polygons have no row in the CSV. "
                 "They are kept, as in WRI's FileGDB layer, with null indicator columns.")
    if r["csv_keys_without_polygon"]:
        keys = ", ".join(str(k) for k in r["csv_keys_without_polygon"])
        n.append(f"CSV rows for `pfaf_id` {keys} have no polygon in the FileGDB layer and are "
                 "not in this file.")
    if r["empty_polygons"]:
        n.append(f"{len(r['empty_polygons'])} polygons are empty in the FileGDB itself; their "
                 "rows are kept with an empty MULTIPOLYGON and a null `bbox`.")
    n.append(f"{r['invalid_polygons_repaired']} invalid source polygons were repaired with "
             "DuckDB `ST_MakeValid`, keeping polygon parts only. Category columns (`*_cat`, `*_x_c`) are "
             "stored as INTEGER (WRI's CSV has DOUBLE or BIGINT; every value is whole). All other values, including WRI's -9999, 9999, -1 "
             "and 1 sentinels, are unchanged.")
    n.append("Rows are in Hilbert order; the file has a `bbox` covering column (GeoParquet "
             f"1.1). The PMTiles carry {len(r['tile_columns'])} of the {len(r['columns'])} "
             "columns (identifiers, the style categories and the category labels; the "
             "list is in the `pmtiles` asset description) and were built with tippecanoe "
             + " ".join(aq.TIPPECANOE_ARGS) + ".")
    return " ".join(n)


KNOWN_ISSUES = {
    "baseline-annual": [
        "WRI states that Aqueduct risk indicators cannot be measured directly and have not "
        "been validated (README.xlsx in the download, Cautions 1).",
        "Aqueduct does not model inter-basin transfers (README.xlsx, Cautions 2).",
        "Groundwater table decline, the flood, drought, water quality and regulatory "
        "indicators were not recomputed for 4.0; they carry Aqueduct 3.0 values (data "
        "dictionary, 'Last Update').",
        "`rri` and `ucw` are national values, the same over every polygon of a country "
        "(AGENTS.md has the check); the technical note gives each indicator's source "
        "resolution.",
        "The data dictionary lists `_cat` as integer; the CSV stores it as a decimal. This "
        "mirror casts it to INTEGER.",
    ],
    "baseline-monthly": [
        "WRI's data dictionary lists a `month` column; the download has none. The month is in "
        "the column name instead (`bws_07_raw` is July).",
        "WRI states that Aqueduct risk indicators cannot be measured directly and have not "
        "been validated (README.xlsx, Cautions 1).",
    ],
    "future-annual": [
        "WRI's data dictionary names the business-as-usual scenario 'SSP 3 RCP 7.0' in its "
        "table and 'ssp2 rcp70' in its example; the technical note says SSP3-7.0.",
        "Future livestock demand is held at 2014 levels and crop extents are static after 2050 "
        "(README.xlsx, Cautions 3).",
        "Comparisons with Aqueduct 3.0 projections should be made with caution (README.xlsx, "
        "Cautions 4).",
        "Category labels use different capitalisation from the baseline files (for example "
        "'Low-medium (10-20%)' here and 'Low - Medium (10-20%)' in baseline-annual). Match on "
        "the integer category columns when comparing files.",
    ],
}


def collection_description(cid: str, rep: dict) -> str:
    t = TEXT[cid]
    r = rep[cid]
    return (f"[World Resources Institute (WRI)](https://www.wri.org/aqueduct) Aqueduct 4.0: "
            f"{t['what']}. Each of the {r['rows']:,} rows is {t['unit']}. GeoParquet with a "
            f"PMTiles copy for maps, converted from WRI's [Aqueduct 4.0 data download]"
            f"({aq.DATA_PAGE}) with every value unchanged. Methods are in the "
            f"[technical note]({aq.TECH_NOTE_DOI}) and the columns in WRI's "
            f"[data dictionary]({aq.DICTIONARY_URL}). Read the [agent guide](AGENTS.md) "
            f"before you query: -9999 means no data in most numeric columns, but not in all.")


def build_collection(spec: dict, rep: dict, up: dict, data_dir: Path | None,
                     archives: dict[str, tuple[str, Path]], refresh: set[str] | None = None) -> dict:
    cid = spec["id"]
    r = rep[cid]
    t = TEXT[cid]
    cdir = CAT / cid
    url = f"{PUBLIC}/{cid}/collection.json"
    old = json.loads((cdir / "collection.json").read_text()) if (cdir / "collection.json").exists() else {}
    old_assets = old.get("assets", {})

    def finfo(key: str, name: str) -> dict:
        # Read sizes and checksums from the data dir only for the collections
        # being republished; the others keep what the bucket serves.
        if data_dir and (refresh is None or cid in refresh):
            return file_info(data_dir / cid / name)
        if key in old_assets and "file:checksum" in old_assets[key]:
            return {k: old_assets[key][k] for k in ("file:size", "file:checksum")}
        raise SystemExit(f"{cid}: no {name} in a data dir and no previous checksum; pass --data-dir")

    # styles
    style_assets = {}
    for st in spec["styles"]:
        prof = r["profiles"][st["label_column"]]
        sobj = build_style(spec, st, prof)
        spath = cdir / "styles" / f"{st['id']}.json"
        dump(spath, sobj)
        style_assets[f"style-{st['id']}"] = {
            "href": f"./styles/{st['id']}.json",
            "type": "application/vnd.mapbox.style+json",
            "title": st["title"],
            "description": st["description"],
            "roles": ["style", "default"] if st["default"] else ["style"],
            **file_info(spath),
        }

    columns = [{"name": n, "type": col_type(ty),
                "description": describe(n, r["labels"], r.get("sentinel_9999"))}
               for n, ty in r["columns"]]
    assets = {
        "data": {
            "href": f"./{cid}.parquet",
            "type": "application/vnd.apache.parquet",
            "title": f"{t['title']}, GeoParquet (sub-basin polygons, all columns)",
            "description": "Every column of WRI's table, joined to the sub-basin polygons. "
                           "Hilbert-ordered, with a bbox covering column. -9999 is no data "
                           "in most columns; table:columns gives each column's special values.",
            "roles": ["data"],
            **finfo("data", f"{cid}.parquet"),
            "table:primary_geometry": "geometry",
            "table:row_count": r["rows"],
        },
        "pmtiles": {
            "href": f"./{cid}.pmtiles",
            "type": "application/vnd.pmtiles",
            "title": f"{t['title']}, PMTiles (layer: {cid}; identifiers, categories, labels)",
            "description": "Vector tiles, zoom 0 to 9, for the styles below. Carries these "
                           "columns only: " + ", ".join(f"`{c}`" for c in r["tile_columns"]) +
                           ". Query the GeoParquet for the rest.",
            "roles": ["visual"],
            **finfo("pmtiles", f"{cid}.pmtiles"),
            "pmtiles:layers": [cid],
        },
        **style_assets,
    }
    # Earlier versions: kept from the previous collection.json, plus the one
    # tools/sync.py archived in this run. Never removed.
    for key, a in old_assets.items():
        if key.startswith("version-"):
            assets[key] = a
    if cid in archives:
        label, path = archives[cid]
        info = file_info(path)
        prev = old_assets.get(f"version-{label}")
        if prev and prev.get("file:checksum") != info["file:checksum"]:
            raise SystemExit(f"{cid}: version-{label} already records a different file; "
                             "an archive is never replaced")
        assets[f"version-{label}"] = {
            "href": f"./versions/{label}.parquet",
            "type": "application/vnd.apache.parquet",
            "title": f"Earlier version of this collection, synced {label}",
            "description": "The GeoParquet this collection served before the sync that "
                           "replaced it. Never overwritten.",
            "roles": ["archive"],
            **info,
        }
    if (cdir / "thumbnail.png").exists():
        assets["thumbnail"] = {
            "href": "./thumbnail.png", "type": "image/png",
            "title": f"{t['title']}: default style over a light basemap",
            "description": "Whole-world render of the default style.",
            "roles": ["thumbnail"], **file_info(cdir / "thumbnail.png")}
    assets["source"] = {
        "href": aq.ZIP_URL, "type": "application/zip",
        "title": "WRI Aqueduct 4.0 water risk data download (zip: CSV tables, FileGDB, README.xlsx)",
        "description": "The upstream file this collection was converted from, at WRI.",
        "roles": ["source"], "file:size": up["zip"]["content_length"],
        "file:checksum": "1220" + up["zip"].get("sha256", rep["_source"]["zip_sha256"])}
    docs = up["documents"]
    assets["technical-note"] = {
        "href": aq.TECH_NOTE_URL, "type": "application/pdf",
        "title": "Aqueduct 4.0 technical note (WRI, August 2023)",
        "description": "Kuzma et al. 2023. Defines every indicator, its unit, its category "
                       "thresholds and its limitations, and the industry weights.",
        "roles": ["metadata"], "file:size": docs["technical_note"]["content_length"],
        "file:checksum": "1220" + docs["technical_note"]["sha256"]}
    assets["data-dictionary"] = {
        "href": aq.DICTIONARY_RAW, "type": "text/markdown",
        "title": "Aqueduct 4.0 water risk atlas data dictionary (WRI, GitHub)",
        "description": "WRI's column naming scheme for the baseline annual, baseline monthly "
                       f"and future annual tables, at wri/Aqueduct40 commit "
                       f"{aq.DICTIONARY_COMMIT[:7]}.",
        "roles": ["metadata"], "file:size": docs["data_dictionary"]["content_length"],
        "file:checksum": "1220" + docs["data_dictionary"]["sha256"]}

    links = [
        {"rel": "root", "href": "../catalog.json", "type": "application/json",
         "title": "WRI Aqueduct 4.0 water risk indicators"},
        {"rel": "parent", "href": "../catalog.json", "type": "application/json",
         "title": "WRI Aqueduct 4.0 water risk indicators"},
        {"rel": "self", "href": url, "type": "application/json", "title": t["title"]},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
         "title": "Collection README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
         "title": "Collection agent guide"},
        {"rel": "via", "href": aq.DATA_PAGE, "type": "text/html",
         "title": "WRI data page: Aqueduct 4.0 global maps data (original source)"},
        {"rel": "license", "href": LICENSE_URL, "type": "text/html",
         "title": "Creative Commons Attribution 4.0 International (CC BY 4.0)"},
        {"rel": "license", "href": aq.LICENSE_TXT_URL, "type": "text/html",
         "title": "WRI's licence statement for Aqueduct 4.0 (wri/Aqueduct40 LICENSE.txt)"},
        {"rel": "cite-as", "href": aq.TECH_NOTE_DOI, "type": "text/html",
         "title": "Kuzma et al. 2023, Aqueduct 4.0 technical note (DOI)"},
        {"rel": "pmtiles", "href": f"./{cid}.pmtiles", "type": "application/vnd.pmtiles",
         "title": f"{t['title']}, PMTiles (layer: {cid})", "pmtiles:layers": [cid]},
        *nav_links(url, t["title"]),
    ]
    coll = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": EXT,
        "id": cid,
        "title": t["title"],
        "description": collection_description(cid, rep),
        "license": "CC-BY-4.0",
        "keywords": COMMON_KEYWORDS + t["keywords"],
        "providers": PROVIDERS,
        "attribution": ATTRIBUTION,
        "sci:citation": CITATION,
        "extent": {"spatial": {"bbox": [[max(-180.0, r["bbox"][0]), max(-90.0, r["bbox"][1]),
                                         min(180.0, r["bbox"][2]), min(90.0, r["bbox"][3])]]},
                   "temporal": {"interval": [t["temporal"]]}},
        "updated": up["synced"],
        "wri:source_updated": up["zip"]["last_modified"],
        "assets": assets,
        "links": links,
        "table:row_count": r["rows"],
        "table:columns": columns,
    }
    dump(cdir / "collection.json", coll)
    write_text(cdir / "README.md", collection_readme(spec, coll, rep, up))
    return coll


def legend_table(spec: dict, rep: dict) -> str:
    out = []
    for st in spec["styles"]:
        prof = rep[spec["id"]]["profiles"][st["label_column"]]
        cats = "; ".join(f"{c}: {lb}" for c, lb, _ in prof if lb is not None)
        out.append(f"| `{st['id']}`{' (default)' if st['default'] else ''} | {st['title']} | "
                   f"`{st['label_column']}` | {cats} |")
    return ("| Style | Shows | Column | Categories in the data (`category: label`) |\n"
            "|---|---|---|---|\n" + "\n".join(out))


def schema_summary(cid: str) -> str:
    if cid == "baseline-annual":
        rows = ["| `string_id`, `aq30_id` | Keys of the polygon (unique) |",
                "| `pfaf_id`, `gid_0`, `gid_1`, `aqid`, `name_0`, `name_1`, `area_km2` | "
                "Sub-basin, country, province and aquifer the polygon belongs to |",
                "| `<ind>_raw`, `<ind>_score`, `<ind>_cat`, `<ind>_label` | One family per "
                "indicator below |",
                "| `w_awr_<weights>_<group>_{raw,score,cat,label}` and `..._tot_weight_fraction` "
                "| Grouped (`qan`, `qal`, `rrr`) and overall (`tot`) risk for each weighting "
                "scheme |"]
    elif cid == "baseline-monthly":
        rows = ["| `pfaf_id` | HydroBASINS level 6 sub-basin (unique) |",
                "| `<ind>_<MM>_{raw,score,cat,label}` | `bws`, `bwd` or `iav` for month `MM` "
                "(01 = January) |"]
    else:
        rows = ["| `pfaf_id` | HydroBASINS level 6 sub-basin (unique) |",
                "| `fid` | WRI feature id (not a join key) |",
                "| `<scenario><yy>_<ind>_x_{r,s,c,l}` | scenario `bau`/`opt`/`pes`, year `30`/"
                "`50`/`80`, indicator, then raw, score, category, label. `ba` and `ww` have "
                "only `r` and `l` |"]
    head = "| Columns | Meaning |\n|---|---|\n"
    body = head + "\n".join(rows)
    if cid == "baseline-annual":
        body += "\n\n| `<ind>` | Indicator | Group | Raw value |\n|---|---|---|---|\n" + "\n".join(
            f"| `{k}` | {v[0]} | {v[1]} | {v[3]} |" for k, v in INDICATORS.items())
        body += ("\n\nWeighting schemes `<weights>`: " +
                 ", ".join(f"`{k}` {v}" for k, v in WEIGHTS.items()) + ".")
    elif cid == "baseline-monthly":
        body += "\n\n| `<ind>` | Indicator | Raw value |\n|---|---|---|\n" + "\n".join(
            f"| `{k}` | {INDICATORS[k][0]} | {INDICATORS[k][3]} |" for k in ("bws", "bwd", "iav"))
    else:
        body += "\n\n| `<ind>` | Indicator | Raw value |\n|---|---|---|\n" + "\n".join(
            f"| `{k}` | {v[0]} | {v[1]} |" for k, v in FUTURE_IND.items())
        body += ("\n\n| Scenario | Name | CMIP6 pathway |\n|---|---|---|\n" + "\n".join(
            f"| `{k}` | {v[0]} | {v[1]} |" for k, v in SCENARIOS.items()))
        body += ("\n\n| Year code | Milestone | Period |\n|---|---|---|\n" + "\n".join(
            f"| `{k}` | {v[0]} | {v[1]} |" for k, v in YEARS.items()))
    return body


FOUR = {
    "baseline-annual": "Each indicator comes as four columns: `raw` (the value in its own unit), "
                       "`score` (0-5), `cat` (integer category) and `label` (the category name "
                       "with its thresholds).",
    "baseline-monthly": "Each indicator and month comes as four columns: `raw`, `score`, `cat` "
                        "and `label`.",
    "future-annual": "Each indicator comes as `_r` (raw), `_s` (score), `_c` (category) and `_l` "
                     "(label); supply and demand have `_r` and `_l` only.",
}

QUICKSTART = {
    "baseline-annual": """```sql
INSTALL spatial; LOAD spatial;
-- Countries with the largest area at extremely high baseline water stress (category 4)
SELECT name_0, round(sum(area_km2)) AS km2_extremely_high
FROM read_parquet('{url}')
WHERE bws_cat = 4
GROUP BY name_0
ORDER BY km2_extremely_high DESC
LIMIT 5;
```""",
    "baseline-monthly": """```sql
-- Sub-basins at extremely high water stress (category 4) in July but low (category 0) in January
SELECT count(*) AS seasonal_hotspots
FROM read_parquet('{url}')
WHERE bws_07_cat = 4 AND bws_01_cat = 0;
```""",
    "future-annual": """```sql
-- Sub-basins by 2050 business-as-usual water stress category
SELECT bau50_ws_x_c AS category, bau50_ws_x_l AS label, count(*) AS sub_basins
FROM read_parquet('{url}')
GROUP BY ALL
ORDER BY category NULLS LAST;
```""",
}


def collection_readme(spec: dict, coll: dict, rep: dict, up: dict) -> str:
    cid = spec["id"]
    url = f"{PUBLIC}/{cid}/collection.json"
    data_url = f"{PUBLIC}/{cid}/{cid}.parquet"
    r = rep[cid]
    known = "\n".join(f"- {k}" for k in KNOWN_ISSUES[cid])
    return f"""# {coll['title']}

{nav_line(url)}

License: [CC BY 4.0]({LICENSE_URL}), as stated by WRI in [LICENSE.txt]({aq.LICENSE_TXT_URL}). Attribution: {ATTRIBUTION}.

{coll['description']}

## What the data describes

Aqueduct is WRI's global water risk framework. Each indicator is computed from the PCR-GLOBWB 2 global hydrological model or from a published source dataset, then mapped to a 0-5 score and five categories with WRI's thresholds ([technical note]({aq.TECH_NOTE_DOI}), section "Indicators"). The file has {r['rows']:,} rows (`table:row_count` in [collection.json](collection.json)). WRI's technical note is dated August 2023; the zip was last modified upstream on {up['zip']['last_modified'][:10]}.

## Columns

{schema_summary(cid)}

Every column has a description in `table:columns` in [collection.json](collection.json). {FOUR[cid]}

## Quick start

{QUICKSTART[cid].format(url=data_url)}

## Map styles

{legend_table(spec, rep)}

Colours: grey is category -1 (for example arid and low water use), dark grey is category -9999 (no data, except in groundwater table decline, where it is 'Insignificant Trend'), light grey a polygon with no value.

## Known limitations

{known}

## Provenance

- Source: [WRI Aqueduct 4.0 data download]({aq.ZIP_URL}), from the [data page]({aq.DATA_PAGE}).
- Processing: {processing_notes(cid, rep)}
- Updates: see [How this mirror stays current]({REPO}#how-this-mirror-stays-current).

## Citation

{CITATION}
"""


def root(colls: list[dict], up: dict) -> None:
    url = f"{PUBLIC}/catalog.json"
    title = "WRI Aqueduct 4.0 water risk indicators"
    desc = ("Mirror of the [World Resources Institute (WRI)](https://www.wri.org/aqueduct) "
            "Aqueduct 4.0 global water risk indicators: baseline annual, baseline monthly and "
            "future (2030, 2050, 2080) projections for HydroBASINS level 6 sub-basins, as "
            "GeoParquet with PMTiles map tiles and data-driven styles. Converted from WRI's "
            f"[data download]({aq.DATA_PAGE}) with values unchanged, under CC BY 4.0. Start "
            "with the [agent guide](AGENTS.md).")
    links = [
        {"rel": "root", "href": "./catalog.json", "type": "application/json", "title": title},
        {"rel": "self", "href": url, "type": "application/json", "title": title},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
         "title": "Catalog README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
         "title": "Catalog agent guide"},
        {"rel": "icon", "href": "./_assets/icon.png", "type": "image/png",
         "title": "Water drop over the five water stress classes (not a WRI logo)"},
        {"rel": "via", "href": aq.DATA_PAGE, "type": "text/html",
         "title": "WRI data page: Aqueduct 4.0 global maps data (original source)"},
        {"rel": "license", "href": LICENSE_URL, "type": "text/html",
         "title": "Creative Commons Attribution 4.0 International (CC BY 4.0)"},
        *[{"rel": "child", "href": f"./{c['id']}/collection.json", "type": "application/json",
           "title": c["title"]} for c in colls],
        *nav_links(url, title),
    ]
    cat = {"type": "Catalog", "stac_version": "1.1.0", "stac_extensions": [SCHEMA],
           "id": SLUG, "title": title, "description": desc,
           "updated": max(c["updated"] for c in colls), "links": links}
    dump(CAT / "catalog.json", cat)
    rows = "\n".join(
        f"| [{c['title']}]({browser(PUBLIC + '/' + c['id'] + '/collection.json')}) | "
        f"{c['table:row_count']:,} | [README]({c['id']}/README.md) · [AGENTS.md]({c['id']}/AGENTS.md) |"
        for c in colls)
    write_text(CAT / "README.md", f"""# {title}

{nav_line(url)}

License: [CC BY 4.0]({LICENSE_URL}), as stated by WRI in [LICENSE.txt]({aq.LICENSE_TXT_URL}). Attribution: {ATTRIBUTION}.

{desc}

Aqueduct estimates where water is scarce, where floods and droughts threaten people, and where water quality and governance raise the risk for users of water. WRI publishes the indicators for every HydroBASINS level 6 sub-basin. Companies, investors and public agencies use them to compare water risk between places; WRI's [technical note]({aq.TECH_NOTE_DOI}) explains each indicator and its limits.

## Collections

| Collection | Rows | Docs |
|---|---|---|
{rows}

Each collection has one GeoParquet file with every source column, a PMTiles file for maps and several styles. The three join on `pfaf_id`; see [AGENTS.md](AGENTS.md).

## Provenance

- Producer: [World Resources Institute](https://www.wri.org/aqueduct). Source: [Aqueduct 4.0 data download]({aq.ZIP_URL}).
- Host: Portolan Mirrors ({CONTACT}), from the [source repository]({REPO}).
- The mirror checks the WRI download each week; see [How this mirror stays current]({REPO}#how-this-mirror-stays-current).

## Citation

{CITATION}
""")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path, help="built files, for sizes and checksums")
    ap.add_argument("--archive", action="append", default=[], metavar="ID:LABEL:PATH",
                    help="record an archived earlier version (tools/sync.py passes this)")
    ap.add_argument("--refresh", help="with --data-dir: comma-separated collections whose "
                    "data and PMTiles sizes and checksums to read (default: all)")
    args = ap.parse_args()
    refresh = set(args.refresh.split(",")) if args.refresh else None
    archives = {}
    for a in args.archive:
        cid, label, path = a.split(":", 2)
        archives[cid] = (label, Path(path))
    rep = json.loads((ROOT / "tools" / "build_report.json").read_text())
    up = json.loads((ROOT / "tools" / "upstream.json").read_text())
    colls = [build_collection(s, rep, up, args.data_dir.resolve() if args.data_dir else None,
                              archives, refresh)
             for s in aq.COLLECTIONS]
    root(colls, up)
    print("catalog written")


if __name__ == "__main__":
    main()
