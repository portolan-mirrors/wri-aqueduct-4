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

- **-9999 is no data** in the `raw`, `score` and `cat` columns, with a `label` of "No Data" (or "No data" in the grouped scores). An average over a raw column without a filter is wrong. Filter `<ind>_cat >= 0`, or `<ind>_raw > -9999` when you need category -1 too.
- **Category -1 is not low risk.** It is "Arid and Low Water Use" for water stress and depletion (raw value 1, score 5), "No Risk" for coastal flood risk and "No to Low Wastewater Collected" for untreated wastewater ([technical note](https://doi.org/10.46830/writn.23.00061), "Conversion to risk categories").
- **Raw ratios are fractions**, not percentages: `bws_raw` 0.4 is 40%. The labels give the thresholds in percent.
- **Labels differ in spelling between files.** Baseline files write "Low - Medium (10-20%)", future-annual writes "Low-medium (10-20%)". Compare the integer categories, not the labels.
- **Null is not -9999.** In baseline-monthly and future-annual, 563 sub-basins have a polygon but no row in WRI's table; every indicator column is null there. Most are in Greenland. Check: `SELECT count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet') WHERE bau50_ws_x_r IS NULL;`
- **`pfaf_id` -9999** in baseline-annual marks pieces outside every sub-basin (mostly Antarctica); `gid_1` is the string '-9999' and `aqid` -9999 where a piece is outside any province or aquifer. In `string_id` the same gaps read `None`.

## CRS

All geometry is OGC:CRS84 (longitude, latitude in degrees, as in WRI's FileGDB). Use the `area_km2` column for areas, not the area of the geometry in degrees.

## Structure

Each collection has its GeoParquet (`data` asset), a PMTiles file with a subset of columns for maps (`pmtiles` link), several styles under `styles/`, a thumbnail, and links to WRI's zip (`source`), technical note and data dictionary (`metadata`). Assets and structural links resolve relative to the object that carries them. Column descriptions are in each collection's `table:columns`.
