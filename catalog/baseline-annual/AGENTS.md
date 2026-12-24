# AGENTS.md: baseline-annual

Data: `https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet` (GeoParquet 1.1, CRS84, `bbox` covering column). Read the [catalog guide](../AGENTS.md) first for -9999, category -1 and the join rules.

## What a row is

One polygon that is the union of a HydroBASINS level 6 sub-basin (`pfaf_id`), a GADM level-1 province (`gid_1`) and a WHYMAP aquifer (`aqid`), as WRI built it. `aq30_id` and `string_id` are unique. The polygon carries the 13 indicators and the grouped scores. WRI's data dictionary says this is "the dataset that most users are interested in".

## Column families

- `<ind>_raw|_score|_cat|_label` for `bws bwd iav sev gtd rfr cfr drr ucw cep udw usa rri`. Units per indicator are in `table:columns` and the [README](README.md).
- `w_awr_<scheme>_<group>_raw|_score|_cat|_label`: weighted aggregated water risk. `<scheme>` is `def` (default) or an industry (`agr che con elp fnb min ong smc tex`); `<group>` is `qan` (quantity), `qal` (quality), `rrr` (regulatory and reputational) or `tot` (overall). `_score` is the raw composite remapped by quantile, so the score categories hold similar numbers of polygons.
- `w_awr_<scheme>_tot_weight_fraction`: the share of the scheme's weight that indicators with data contribute. Below 1 where some indicators are missing, so the overall score rests on fewer indicators there.

## Resolution differs by indicator

The sub-basin indicators (`bws bwd iav sev`) take one value per `pfaf_id`. Others come from coarser sources and repeat over large areas: `rri` and `ucw` have one value per country (this returns 0):

```sql
SELECT count(*) FROM (
  SELECT gid_0 FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
  WHERE gid_0 IS NOT NULL GROUP BY gid_0
  HAVING count(DISTINCT rri_raw) > 1 OR count(DISTINCT ucw_raw) > 1);
```

The technical note gives each indicator's source resolution. Do not read a province-level difference in `rri` or `ucw` as real.

## Recipes

Area-weighted share of the land in each water stress class (weights by `area_km2`, not by polygon count):

```sql
SELECT bws_cat, bws_label,
       round(100 * sum(area_km2) / sum(sum(area_km2)) OVER (), 1) AS pct_of_area
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
GROUP BY ALL ORDER BY bws_cat;
```

Overall water risk for a point (Cairo), using the bbox covering column to skip row groups:

```sql
INSTALL spatial; LOAD spatial;
SELECT name_0, name_1, pfaf_id, w_awr_def_tot_label, bws_label, rfr_label
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
WHERE bbox.xmin <= 31.24 AND bbox.xmax >= 31.24 AND bbox.ymin <= 30.04 AND bbox.ymax >= 30.04
  AND ST_Contains(geometry, ST_Point(31.24, 30.04));
```

Baseline against 2050 business as usual, one row per sub-basin (joins [future-annual](../future-annual/AGENTS.md)):

```sql
WITH b AS (
  SELECT pfaf_id, any_value(bws_cat) AS bws_cat
  FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
  WHERE pfaf_id <> -9999 GROUP BY pfaf_id)
SELECT b.bws_cat AS baseline, f.bau50_ws_x_c AS bau_2050, count(*) AS sub_basins
FROM b JOIN read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet') f USING (pfaf_id)
WHERE b.bws_cat BETWEEN 0 AND 4 AND f.bau50_ws_x_c BETWEEN 0 AND 4
GROUP BY ALL ORDER BY 1, 2;
```

## Quirks

- Some polygons are empty in WRI's FileGDB (the README's provenance gives the count). Their rows are kept with an empty geometry and a null `bbox`; `ST_IsEmpty(geometry)` finds them.
- `bws_raw` and `bwd_raw` are 9999 in some category 4 rows; WRI does not document that value. The build stops if 9999 appears outside category 4, and `table:columns` gives the count. Exclude it before you average: `WHERE bws_raw NOT IN (-9999, 9999) AND bws_cat <> -1`.
- `gtd` uses -9999 with the label "Insignificant Trend" for most rows. That is a finding (no significant decline), not missing data.
- Groundwater, flood, drought, quality and regulatory indicators are Aqueduct 3.0 values carried into 4.0 (data dictionary, "Last Update").

## Provenance

Built by `tools/build_data.py` in the [source repository](https://github.com/portolan-mirrors/wri-aqueduct-4): CSV `Aqueduct40_baseline_annual_y2023m07d05.csv` joined to the `baseline_annual` FileGDB layer on `aq30_id`, after dropping exact duplicate CSV rows. Counts are in the README's provenance section.
