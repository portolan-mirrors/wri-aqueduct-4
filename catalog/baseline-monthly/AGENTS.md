# AGENTS.md: baseline-monthly

Data: `https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet` (GeoParquet 1.1, CRS84). Read the [catalog guide](../AGENTS.md) first for -9999, category -1 and the join rules.

## What a row is

One HydroBASINS level 6 sub-basin, keyed by `pfaf_id` (unique). The table is wide, as WRI ships it: `<ind>_<MM>_<type>` where `<ind>` is `bws` (water stress), `bwd` (water depletion) or `iav` (interannual variability), `MM` is the month `01` to `12`, and `<type>` is `raw`, `score`, `cat` or `label`. WRI's data dictionary mentions a `month` column; the download has none.

## Recipes

Long form, one row per month, for one sub-basin (216041, the Erbo sub-basin the technical note uses as its example in Figure 4):

```sql
SELECT pfaf_id, CAST(substr(col, 5, 2) AS INTEGER) AS month, cat
FROM (
  UNPIVOT (
    SELECT pfaf_id, COLUMNS('^bws_\d\d_cat$')
    FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet')
    WHERE pfaf_id = 216041
  ) ON COLUMNS('^bws_') INTO NAME col VALUE cat
)
ORDER BY month;
```

Months in which a sub-basin is at extremely high stress (category 4), as a list:

```sql
SELECT pfaf_id,
       list_filter(range(1, 13),
         lambda m: [bws_01_cat, bws_02_cat, bws_03_cat, bws_04_cat, bws_05_cat, bws_06_cat,
               bws_07_cat, bws_08_cat, bws_09_cat, bws_10_cat, bws_11_cat, bws_12_cat][m] = 4) AS months_extremely_high
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet')
WHERE bws_07_cat = 4
LIMIT 5;
```

Sub-basins whose stress swings from low in January to extremely high in July:

```sql
SELECT count(*) AS seasonal_hotspots
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet')
WHERE bws_07_cat = 4 AND bws_01_cat = 0;
```

## Quirks

- Some sub-basins have a polygon and null in every indicator column: WRI's monthly table has no row for them. They are the same sub-basins that are null in future-annual; the [catalog guide](../AGENTS.md) counts them.
- WRI's table also has a row for `pfaf_id` 353020, which has no polygon in the FileGDB's monthly layer, so it is not in this file. baseline-annual does have polygons for 353020.
- Arid and low water use is decided once per year: a sub-basin in category -1 is -1 in every month ([technical note](https://doi.org/10.46830/writn.23.00061), "Mask arid and low water use sub-basins").
- `iav` has no category -1; it uses -9999 for no data. This returns 0:

```sql
SELECT count(*) FROM (
  UNPIVOT (SELECT COLUMNS('^iav_\d\d_cat$')
           FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet'))
  ON COLUMNS(*) INTO NAME col VALUE cat)
WHERE cat = -1;
```

## Provenance

Built by `tools/build_data.py` in the [source repository](https://github.com/portolan-mirrors/wri-aqueduct-4): the `baseline_monthly` FileGDB layer left-joined to `Aqueduct40_baseline_monthly_y2023m07d05.csv` on `pfaf_id`, after dropping an exact duplicate CSV row (README provenance).
