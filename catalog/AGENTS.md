# AGENTS.md: WRI Aqueduct 4.0 water risk indicators

Every claim here is quoted from WRI's [technical note](https://doi.org/10.46830/writn.23.00061) or [data dictionary](https://github.com/wri/Aqueduct40/blob/master/data_dictionary_water-risk-atlas.md), or measured from the data with the query beside it.

Root: `https://data.source.coop/portolan-mirrors/wri-aqueduct-4/catalog.json`.

## What this catalog holds

Three collections, one GeoParquet file each, converted from WRI's Aqueduct 4.0 download with values unchanged:

| Collection | One row per | Key | Read it for |
|---|---|---|---|
| [baseline-annual](baseline-annual/AGENTS.md) | sub-basin x province x aquifer piece | `aq30_id` (also `string_id`) | the 13 indicators and the overall and industry risk scores, 1979-2019 |
| [baseline-monthly](baseline-monthly/AGENTS.md) | HydroBASINS level 6 sub-basin | `pfaf_id` | water stress, depletion and interannual variability per month |
| [future-annual](future-annual/AGENTS.md) | HydroBASINS level 6 sub-basin | `pfaf_id` | 2030, 2050 and 2080 projections under three scenarios |

## Join keys

`pfaf_id` (BIGINT, HydroBASINS level 6 Pfafstetter code) joins all three. It is unique in baseline-monthly and future-annual. In baseline-annual it repeats, because WRI splits each sub-basin wherever a province or an aquifer boundary crosses it. Indicators computed per sub-basin (`bws`, `bwd`, `iav`, `sev`) have one value per `pfaf_id` there; the check below returns 0:

```sql
SELECT count(*) AS pfaf_with_two_bws_values FROM (
  SELECT pfaf_id FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
  GROUP BY pfaf_id HAVING count(DISTINCT bws_raw) > 1);
```

Take one row per `pfaf_id` (for example `any_value(bws_cat)`) before you join baseline-annual to the other two, or each sub-basin counts once per piece.

## Quirks that produce silently wrong answers

- **-9999 is no data** in most `raw`, `score` and `cat` columns, with a `label` of "No Data" (or "No data" in the grouped scores). Two exceptions: in groundwater table decline (`gtd_*`) category -9999 is "Insignificant Trend", a result rather than missing data; and `bws_raw` / `bwd_raw` (and their monthly forms) hold an undocumented 9999 in some category 4 rows. `table:columns` in each collection.json lists every column's special values. For an average of a raw value, drop both sentinels: `WHERE <ind>_raw NOT IN (-9999, 9999)`. Category -1 needs a decision per indicator: for water stress and depletion (`bws`, `bwd`, their monthly forms, and `ws`, `wd` in future-annual) its raw value 1 is a placeholder and for `ucw` its raw value -1 is a code, so drop it there; for `cfr` it is "No Risk" with raw value 0, a real zero to keep. For counts or maps by category, keep every category and report it by its label.
- **Category -1 is not low risk.** It is "Arid and Low Water Use" for water stress and depletion (raw value 1, score 5), "No Risk" for coastal flood risk and "No to Low Wastewater Collected" for untreated wastewater ([technical note](https://doi.org/10.46830/writn.23.00061), "Conversion to risk categories").
- **Raw ratios are fractions**, not percentages: `bws_raw` 0.4 is 40%. The labels give the thresholds in percent.
- **Labels differ in spelling between files.** Baseline files write "Low - Medium (10-20%)", future-annual writes "Low-medium (10-20%)". Compare the integer categories, not the labels.
- **Null is not -9999.** Some sub-basins have null in every indicator column of baseline-monthly and future-annual. In baseline-monthly the polygon has no row in WRI's table at all; in future-annual WRI's table has the row with empty values. The largest group is in Greenland; this counts them by country (through baseline-annual's `gid_0`):

```sql
SELECT b.gid_0, count(DISTINCT f.pfaf_id) AS null_sub_basins
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet') f
LEFT JOIN read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet') b USING (pfaf_id)
WHERE f.bau50_ws_x_r IS NULL
GROUP BY ALL ORDER BY null_sub_basins DESC LIMIT 5;
```

They are the same sub-basins in both collections: the sub-basins with every indicator column null in one are exactly those in the other (`differing` returns 0):

```sql
WITH m AS (SELECT pfaf_id FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet')
           WHERE COLUMNS('^(bws|bwd|iav)_\d\d_') IS NULL),
     f AS (SELECT pfaf_id FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet')
           WHERE COLUMNS('_x_[rscl]$') IS NULL)
SELECT (SELECT count(*) FROM (FROM m EXCEPT FROM f))
     + (SELECT count(*) FROM (FROM f EXCEPT FROM m)) AS differing;
```

- **`pfaf_id` -9999** in baseline-annual marks pieces outside every sub-basin, mostly Antarctica by area (the query below gives the share south of 60°S); `gid_1` is the string '-9999' and `aqid` -9999 where a piece is outside any province or aquifer. In `string_id` the same gaps read `None`.

```sql
SELECT round(100 * sum(area_km2) FILTER (WHERE bbox.ymax < -60) / sum(area_km2), 1) AS pct_area_south_of_60s
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet') WHERE pfaf_id = -9999;
```

## CRS

All geometry is OGC:CRS84 (longitude, latitude in degrees, as in WRI's FileGDB). Use the `area_km2` column for areas, not the area of the geometry in degrees.

## Structure

Each collection has its GeoParquet (`data` asset), a PMTiles file with a subset of columns for maps (`pmtiles` link), several styles under `styles/`, a thumbnail, and links to WRI's zip (`source`), technical note and data dictionary (`metadata`). Assets and structural links resolve relative to the object that carries them. Column descriptions are in each collection's `table:columns`.
