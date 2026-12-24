# Aqueduct 4.0 future annual water risk projections

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/collection.json) · [Source repository](https://github.com/portolan-mirrors/wri-aqueduct-4) · [Report a problem](https://github.com/portolan-mirrors/wri-aqueduct-4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/wri-aqueduct-4)

License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated by WRI in [LICENSE.txt](https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt). Attribution: World Resources Institute (WRI), Aqueduct 4.0.

[World Resources Institute (WRI)](https://www.wri.org/aqueduct) Aqueduct 4.0: projected available blue water, gross water demand, water stress, water depletion, interannual variability and seasonal variability for 2030, 2050 and 2080 under three CMIP6 scenarios (optimistic SSP1-2.6, business as usual SSP3-7.0, pessimistic SSP5-8.5), each the median of five climate models. Each of the 16,395 rows is a HydroBASINS level 6 sub-basin, keyed by its Pfafstetter code `pfaf_id`. GeoParquet with a PMTiles copy for maps, converted from WRI's [Aqueduct 4.0 data download](https://www.wri.org/data/aqueduct-global-maps-40-data) with every value unchanged. Methods are in the [technical note](https://doi.org/10.46830/writn.23.00061) and the columns in WRI's [data dictionary](https://github.com/wri/Aqueduct40/blob/master/data_dictionary_water-risk-atlas.md). Read the [agent guide](AGENTS.md) before you query: -9999 means no data in most numeric columns, but not in all.

## What the data describes

Aqueduct is WRI's global water risk framework. Each indicator is computed from the PCR-GLOBWB 2 global hydrological model or from a published source dataset, then mapped to a 0-5 score and five categories with WRI's thresholds ([technical note](https://doi.org/10.46830/writn.23.00061), section "Indicators"). The file has 16,395 rows (`table:row_count` in [collection.json](collection.json)). WRI's technical note is dated August 2023; the zip was last modified upstream on 2023-08-07.

## Columns

| Columns | Meaning |
|---|---|
| `pfaf_id` | HydroBASINS level 6 sub-basin (unique) |
| `fid` | WRI feature id (not a join key) |
| `<scenario><yy>_<ind>_x_{r,s,c,l}` | scenario `bau`/`opt`/`pes`, year `30`/`50`/`80`, indicator, then raw, score, category, label. `ba` and `ww` have only `r` and `l` |

| `<ind>` | Indicator | Raw value |
|---|---|---|
| `ba` | Available blue water | cm/year: renewable supply with upstream consumption removed |
| `ww` | Gross water demand | cm/year: gross withdrawal of all four sectors |
| `ws` | Water stress | ratio of gross demand to available blue water, as a fraction; 1 marks arid and low water use (category -1) |
| `wd` | Water depletion | ratio of consumption to available blue water, as a fraction; 1 marks arid and low water use (category -1) |
| `iv` | Interannual variability | coefficient of variation between years, unitless |
| `sv` | Seasonal variability | coefficient of variation within a year, unitless |

| Scenario | Name | CMIP6 pathway |
|---|---|---|
| `bau` | business as usual | SSP3-7.0 |
| `opt` | optimistic | SSP1-2.6 |
| `pes` | pessimistic | SSP5-8.5 |

| Year code | Milestone | Period |
|---|---|---|
| `30` | 2030 | 2015-2045 |
| `50` | 2050 | 2035-2065 |
| `80` | 2080 | 2065-2095 |

Every column has a description in `table:columns` in [collection.json](collection.json). Each indicator comes as `_r` (raw), `_s` (score), `_c` (category) and `_l` (label); supply and demand have `_r` and `_l` only.

## Quick start

```sql
-- Sub-basins by 2050 business-as-usual water stress category
SELECT bau50_ws_x_c AS category, bau50_ws_x_l AS label, count(*) AS sub_basins
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/future-annual.parquet')
GROUP BY ALL
ORDER BY category NULLS LAST;
```

## Map styles

| Style | Shows | Column | Categories in the data (`category: label`) |
|---|---|---|---|
| `water-stress-2050-bau` (default) | Water stress 2050, business as usual | `bau50_ws_x_l` | -1: Arid and low water use; 0: Low (<10%); 1: Low-medium (10-20%); 2: Medium-high (20-40%); 3: High (40-80%); 4: Extremely high (>80%) |
| `water-stress-2080-pessimistic` | Water stress 2080, pessimistic | `pes80_ws_x_l` | -1: Arid and low water use; 0: Low (<10%); 1: Low-medium (10-20%); 2: Medium-high (20-40%); 3: High (40-80%); 4: Extremely high (>80%) |
| `water-stress-2030-optimistic` | Water stress 2030, optimistic | `opt30_ws_x_l` | -1: Arid and low water use; 0: Low (<10%); 1: Low-medium (10-20%); 2: Medium-high (20-40%); 3: High (40-80%); 4: Extremely high (>80%) |
| `seasonal-variability-2050-bau` | Seasonal variability 2050, business as usual | `bau50_sv_x_l` | -9999: No Data; 0: Low (<0.33); 1: Low - Medium (0.33-0.66); 2: Medium - High (0.66-1.00); 3: High (1.00-1.33); 4: Extremely High (>1.33) |

Colours: grey is category -1 (for example arid and low water use), dark grey is category -9999 (no data, except in groundwater table decline, where it is 'Insignificant Trend'), light grey a polygon with no value.

## Known limitations

- WRI's data dictionary names the business-as-usual scenario 'SSP 3 RCP 7.0' in its table and 'ssp2 rcp70' in its example; the technical note says SSP3-7.0.
- Future livestock demand is held at 2014 levels and crop extents are static after 2050 (README.xlsx, Cautions 3).
- Comparisons with Aqueduct 3.0 projections should be made with caution (README.xlsx, Cautions 4).
- Category labels use different capitalisation from the baseline files (for example 'Low-medium (10-20%)' here and 'Low - Medium (10-20%)' in baseline-annual). Match on the integer category columns when comparing files.

## Provenance

- Source: [WRI Aqueduct 4.0 data download](https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip), from the [data page](https://www.wri.org/data/aqueduct-global-maps-40-data).
- Processing: Built by [tools/build_data.py](https://github.com/portolan-mirrors/wri-aqueduct-4/blob/main/tools/build_data.py) from `aqueduct-4-0-water-risk-data.zip` (sha256 `bd3ed2bce88d6ff1b89191632ad134a2436e1e1d49599382f23a04d513624fc3`). Polygons from layer `future_annual` of the FileGDB in the zip, attributes from the CSV of the same name (WRI's table of record), joined on `pfaf_id`. 1246 invalid source polygons were repaired with DuckDB `ST_MakeValid`, keeping polygon parts only. Category columns (`*_cat`, `*_x_c`) are stored as INTEGER (WRI's CSV has DOUBLE or BIGINT; every value is whole). All other values, including WRI's -9999, 9999, -1 and 1 sentinels, are unchanged. Rows are in Hilbert order; the file has a `bbox` covering column (GeoParquet 1.1). The PMTiles carry 41 of the 184 columns (identifiers, the style categories and the category labels; the list is in the `pmtiles` asset description) and were built with tippecanoe -Z0 -z9 --simplification=10 --drop-smallest-as-needed --no-tile-stats.
- Updates: see [How this mirror stays current](https://github.com/portolan-mirrors/wri-aqueduct-4#how-this-mirror-stays-current).

## Citation

Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, and R. Van Beek. 2023. “Aqueduct 4.0: Updated decision-relevant global water risk indicators.” Technical Note. Washington, DC: World Resources Institute. Available online at: doi.org/10.46830/writn.23.00061.
