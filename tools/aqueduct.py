"""Shared facts about the Aqueduct 4.0 download, used by the build, the
catalog generator, the sync job and the tests.

Every number in EXPECTED was measured from the 2023-07-05 release
(aqueduct-4-0-water-risk-data.zip, ETag 612e5aeca7f46f8a60888a39b5ed5ca6-16).
The build stops when a new zip does not match them, so a changed release is
reviewed by a person before it is published.
"""
from __future__ import annotations

import re

ZIP_URL = "https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip"
DATA_PAGE = "https://www.wri.org/data/aqueduct-global-maps-40-data"
TECH_NOTE_URL = "https://files.wri.org/d8/s3fs-public/2023-08/aqueduct-40-technical-note.pdf"
TECH_NOTE_DOI = "https://doi.org/10.46830/writn.23.00061"
DICTIONARY_URL = ("https://github.com/wri/Aqueduct40/blob/master/"
                  "data_dictionary_water-risk-atlas.md")
# The same dictionary as a raw file at the commit this mirror was documented
# against (wri/Aqueduct40 master on 2026-12-24), so its checksum is stable.
DICTIONARY_COMMIT = "7a836ec90a3530ecebd844a3f20e09eacfae2017"
DICTIONARY_RAW = ("https://raw.githubusercontent.com/wri/Aqueduct40/"
                  f"{DICTIONARY_COMMIT}/data_dictionary_water-risk-atlas.md")
LICENSE_TXT_URL = "https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt"
USER_AGENT = "portolan-mirror-sync/1.0 (+https://github.com/portolan-mirrors/wri-aqueduct-4)"

# WRI's legend groups. Colour per category value (`*_cat` / `*_c`), keyed by
# palette name. -9999 is "No Data" / "Insignificant Trend", -1 is the special
# class each indicator defines ("Arid and Low Water Use", "No Risk", "No to
# Low Wastewater Collected").
PALETTES = {
    # yellow to dark red
    "heat": {4: "#7f0000", 3: "#d7301f", 2: "#fc8d59", 1: "#fdcc8a", 0: "#fef0d9"},
    # pale to dark blue
    "blues": {4: "#08306b", 3: "#2171b5", 2: "#6baed6", 1: "#c6dbef", 0: "#f7fbff"},
    # pale to dark brown
    "browns": {4: "#662506", 3: "#cc4c02", 2: "#fe9929", 1: "#fed98e", 0: "#ffffd4"},
    # pale to dark teal
    "teal": {4: "#00441b", 3: "#238b45", 2: "#66c2a4", 1: "#ccece6", 0: "#f7fcfd"},
    # pale to dark purple
    "purples": {4: "#3f007d", 3: "#6a51a3", 2: "#9e9ac8", 1: "#dadaeb", 0: "#fcfbfd"},
    # pale to dark magenta
    "magenta": {4: "#7a0177", 3: "#c51b8a", 2: "#f768a1", 1: "#fbb4b9", 0: "#feebe2"},
    # pale to dark orange
    "oranges": {4: "#7f2704", 3: "#d94801", 2: "#fd8d3c", 1: "#fdd0a2", 0: "#fff5eb"},
}
SPECIAL = {-1: "#9e9e9e", -9999: "#5c5c5c"}
FALLBACK = "#d0d0d0"

# tippecanoe settings shared by the three collections: whole world at z0,
# sub-basin detail by z9. Polygons too small to see are dropped at low zoom
# to keep tiles under tippecanoe's 500 KB limit; the GeoParquet has them all.
TIPPECANOE_ARGS = [
    "-Z0", "-z9",
    "--simplification=10",
    "--drop-smallest-as-needed",
    "--no-tile-stats",
]


def style(sid, title, column, palette, description, default=False):
    lab = column + ("_label" if not column.endswith("_x") else "_l")
    cat = column + ("_cat" if not column.endswith("_x") else "_c")
    return {"id": sid, "title": title, "label_column": lab, "category_column": cat,
            "palette": palette, "description": description, "default": default}


COLLECTIONS = [
    {
        "id": "baseline-annual",
        "layer": "baseline_annual",
        "csv_glob": "*baseline_annual*.csv",
        "key": "aq30_id",
        "gdb_key": "aq30_id",
        "keep_unmatched_polygons": False,
        "tile_keep": ["string_id", "pfaf_id", "name_0", "name_1"],
        "tile_patterns": [r"^(bws|bwd|iav|sev|gtd|rfr|cfr|drr|ucw|cep|udw|usa|rri)_label$",
                          r"^w_awr_def_(qan|qal|rrr|tot)_label$"],
        "styles": [
            style("water-stress", "Baseline water stress", "bws", "heat",
                  "Category of `bws_label`: the ratio of total water demand to available renewable "
                  "supply. Pale yellow is low (<10%), dark red is extremely high (>80%). Grey is "
                  "arid and low water use, dark grey is no data.", default=True),
            style("overall-water-risk", "Overall water risk (default weights)", "w_awr_def_tot",
                  "purples",
                  "Category of `w_awr_def_tot_label`: all 13 indicators combined with WRI's default "
                  "weights, then remapped by quantile to five classes."),
            style("riverine-flood-risk", "Riverine flood risk", "rfr", "blues",
                  "Category of `rfr_label`: the share of the population expected to be affected by "
                  "riverine floods in an average year, from 0 to 1 in 1,000 up to more than 1 in 100."),
            style("drought-risk", "Drought risk", "drr", "browns",
                  "Category of `drr_label`: drought hazard, exposure and vulnerability combined, "
                  "on WRI's low to high scale (five classes of 0.2)."),
            style("groundwater-table-decline", "Groundwater table decline", "gtd", "teal",
                  "Category of `gtd_label`: average decline of the groundwater table, 1990-2014, "
                  "from rising (<0 cm/y) to over 8 cm/y. Dark grey is an insignificant trend."),
        ],
    },
    {
        "id": "baseline-monthly",
        "layer": "baseline_monthly",
        "csv_glob": "*baseline_monthly*.csv",
        "key": "pfaf_id",
        "gdb_key": "pfaf_id",
        "keep_unmatched_polygons": True,
        "tile_keep": ["pfaf_id"],
        "tile_patterns": [r"^(bws|bwd|iav)_\d\d_label$"],
        "styles": [
            style("water-stress-july", "Water stress in July", "bws_07", "oranges",
                  "Category of `bws_07_label`, baseline water stress in July. Compare with January "
                  "to see the seasonal swing.", default=True),
            style("water-stress-january", "Water stress in January", "bws_01", "teal",
                  "Category of `bws_01_label`, baseline water stress in January."),
            style("water-depletion-august", "Water depletion in August", "bwd_08", "browns",
                  "Category of `bwd_08_label`, the ratio of consumption to available blue water in "
                  "August."),
        ],
    },
    {
        "id": "future-annual",
        "layer": "future_annual",
        "csv_glob": "*future_annual*.csv",
        "key": "pfaf_id",
        "gdb_key": "pfaf_id",
        "keep_unmatched_polygons": False,
        "tile_keep": ["pfaf_id"],
        "tile_patterns": [r"^(bau|opt|pes)(30|50|80)_(ws|wd|iv|sv)_x_l$"],
        "styles": [
            style("water-stress-2050-bau", "Water stress 2050, business as usual", "bau50_ws_x",
                  "magenta",
                  "Category of `bau50_ws_x_l`: projected water stress for 2050 (2035-2065) under "
                  "SSP3-7.0, median of five climate models.", default=True),
            style("water-stress-2080-pessimistic", "Water stress 2080, pessimistic",
                  "pes80_ws_x", "heat",
                  "Category of `pes80_ws_x_l`: projected water stress for 2080 (2065-2095) under "
                  "SSP5-8.5."),
            style("water-stress-2030-optimistic", "Water stress 2030, optimistic",
                  "opt30_ws_x", "teal",
                  "Category of `opt30_ws_x_l`: projected water stress for 2030 (2015-2045) under "
                  "SSP1-2.6."),
            style("seasonal-variability-2050-bau", "Seasonal variability 2050, business as usual",
                  "bau50_sv_x", "blues",
                  "Category of `bau50_sv_x_l`: projected within-year variability of available "
                  "water for 2050 under SSP3-7.0."),
        ],
    },
]

EXPECTED = {
    "baseline-annual": {"csv_rows": 68510, "polygons": 68506, "rows": 68506,
                        "polygons_without_csv_row": 0, "csv_keys_without_polygon": [],
                        "empty_polygons": 12},
    "baseline-monthly": {"csv_rows": 15834, "polygons": 16395, "rows": 16395,
                         "polygons_without_csv_row": 563,
                         "csv_keys_without_polygon": [353020], "empty_polygons": 0},
    "future-annual": {"csv_rows": 16395, "polygons": 16395, "rows": 16395,
                      "polygons_without_csv_row": 0, "csv_keys_without_polygon": [],
                      "empty_polygons": 0},
}

_CAT = re.compile(r"(_cat|_x_c)$")


def is_category(col: str) -> bool:
    return bool(_CAT.search(col))


def tile_columns(spec: dict, cols: list[str]) -> list[str]:
    pats = [re.compile(p) for p in spec["tile_patterns"]]
    keep = [c for c in cols if c in spec["tile_keep"] or any(p.match(c) for p in pats)]
    for st in spec["styles"]:
        for c in (st["label_column"], st["category_column"]):
            if c not in keep:
                keep.append(c)
    return keep
