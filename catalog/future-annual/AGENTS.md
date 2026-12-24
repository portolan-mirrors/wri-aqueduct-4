# AGENTS.md: future-annual

Data: `https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet` (GeoParquet 1.1, CRS84). Read the [catalog guide](../AGENTS.md) first for -9999, category -1 and the join rules.

## What a row is

One HydroBASINS level 6 sub-basin, keyed by `pfaf_id` (unique). `fid` is WRI's row id and joins nothing. Columns are `<scenario><yy>_<ind>_x_<type>`:

- `<scenario>`: `opt` optimistic (SSP1-2.6), `bau` business as usual (SSP3-7.0), `pes` pessimistic (SSP5-8.5).
- `<yy>`: `30` for 2030 (2015-2045), `50` for 2050 (2035-2065), `80` for 2080 (2065-2095).
- `<ind>`: `ba` available blue water and `ww` gross demand (cm/year, `r` and `l` only), `ws` water stress, `wd` water depletion, `iv` interannual variability, `sv` seasonal variability (`r`, `s`, `c`, `l`).
- `_x_`: WRI's code for "absolute value (median of the 5 GCMs)". Minimum, maximum and spread across models are not in the download.

Scenario, period and model names are from the [technical note](https://doi.org/10.46830/writn.23.00061), "Future projections". WRI's data dictionary also calls `bau` "ssp2 rcp70" once; the technical note and the dictionary's own table say SSP3-7.0.

## Recipes

Water stress trajectory for one sub-basin across scenarios and years, long form:

```sql
SELECT substr(col, 1, 3) AS scenario, '20' || substr(col, 4, 2) AS year, raw
FROM (
  UNPIVOT (
    SELECT pfaf_id, COLUMNS('^(opt|bau|pes)\d\d_ws_x_r$')
    FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet')
    WHERE pfaf_id = 216041
  ) ON COLUMNS('_ws_x_r$') INTO NAME col VALUE raw
)
ORDER BY scenario, year;
```

Sub-basins that move up at least one water stress category from the optimistic 2030 case to the pessimistic 2080 case:

```sql
SELECT count(*) AS sub_basins_worsening
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet')
WHERE opt30_ws_x_c BETWEEN 0 AND 4 AND pes80_ws_x_c BETWEEN 0 AND 4
  AND pes80_ws_x_c > opt30_ws_x_c;
```

Supply and demand, which the stress ratio is built from (cm/year over the sub-basin):

```sql
SELECT pfaf_id, bau50_ba_x_r AS supply_cm, bau50_ww_x_r AS demand_cm, bau50_ws_x_r AS stress
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet')
WHERE bau50_ws_x_c = 4 AND bau50_ws_x_r < 9999
ORDER BY demand_cm DESC
LIMIT 5;
```

## Quirks

- Some sub-basins are null in every indicator column (WRI's table has the row with no values). The [catalog guide](../AGENTS.md) counts them by country.
- Labels are spelled differently from the baseline files ("Low-medium (10-20%)" against "Low - Medium (10-20%)"). Compare `_c` categories across files.
- `ws` and `wd` raw values of 1 mark arid and low water use (category -1, score 5); 9999 is not documented by WRI; the build stops if it appears outside category 4, and `table:columns` gives the count.
- These are projections from one hydrological model (PCR-GLOBWB 2) forced by five CMIP6 models, bias-corrected to the baseline. Future livestock demand stays at 2014 levels and crop extents are static after 2050 (README.xlsx in the download, Cautions 3).

## Provenance

Built by `tools/build_data.py` in the [source repository](https://github.com/portolan-mirrors/wri-aqueduct-4): the `future_annual` FileGDB layer joined to `Aqueduct40_future_annual_y2023m07d05.csv` on `pfaf_id`.
