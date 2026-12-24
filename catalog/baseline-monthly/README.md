# Aqueduct 4.0 baseline monthly water risk

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/collection.json) · [Source repository](https://github.com/portolan-mirrors/wri-aqueduct-4) · [Report a problem](https://github.com/portolan-mirrors/wri-aqueduct-4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/wri-aqueduct-4)

License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated by WRI in [LICENSE.txt](https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt). Attribution: World Resources Institute (WRI), Aqueduct 4.0.

[World Resources Institute (WRI)](https://www.wri.org/aqueduct) Aqueduct 4.0: baseline water stress, water depletion and interannual variability for each of the 12 months, for the current baseline (1979-2019). Each of the 16,395 rows is a HydroBASINS level 6 sub-basin, keyed by its Pfafstetter code `pfaf_id`. GeoParquet with a PMTiles copy for maps, converted from WRI's [Aqueduct 4.0 data download](https://www.wri.org/data/aqueduct-global-maps-40-data) with every value unchanged. Methods are in the [technical note](https://doi.org/10.46830/writn.23.00061) and the columns in WRI's [data dictionary](https://github.com/wri/Aqueduct40/blob/master/data_dictionary_water-risk-atlas.md). Read the [agent guide](AGENTS.md) before you query: -9999 means no data in most numeric columns, but not in all.

## What the data describes

Aqueduct is WRI's global water risk framework. Each indicator is computed from the PCR-GLOBWB 2 global hydrological model or from a published source dataset, then mapped to a 0-5 score and five categories with WRI's thresholds ([technical note](https://doi.org/10.46830/writn.23.00061), section "Indicators"). The file has 16,395 rows (`table:row_count` in [collection.json](collection.json)). WRI's technical note is dated August 2023; the zip was last modified upstream on 2023-08-07.

## Columns

| Columns | Meaning |
|---|---|
| `pfaf_id` | HydroBASINS level 6 sub-basin (unique) |
| `<ind>_<MM>_{raw,score,cat,label}` | `bws`, `bwd` or `iav` for month `MM` (01 = January) |

| `<ind>` | Indicator | Raw value |
|---|---|---|
| `bws` | Baseline water stress | ratio of total water demand (gross withdrawal) to available renewable surface and groundwater supply, as a fraction (0.4 = 40%). 1 marks arid and low water use sub-basins (category -1) |
| `bwd` | Baseline water depletion | ratio of total water consumption to available blue water, as a fraction. 1 marks arid and low water use sub-basins (category -1) |
| `iav` | Interannual variability | coefficient of variation (standard deviation divided by mean) of available water between years, unitless |

Every column has a description in `table:columns` in [collection.json](collection.json). Each indicator and month comes as four columns: `raw`, `score`, `cat` and `label`.

## Quick start

```sql
-- Sub-basins at extremely high water stress (category 4) in July but low (category 0) in January
SELECT count(*) AS seasonal_hotspots
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/baseline-monthly.parquet')
WHERE bws_07_cat = 4 AND bws_01_cat = 0;
```

## Map styles

| Style | Shows | Column | Categories in the data (`category: label`) |
|---|---|---|---|
| `water-stress-july` (default) | Water stress in July | `bws_07_label` | -1: Arid and Low Water Use; 0: Low (<10%); 1: Low - Medium (10-20%); 2: Medium - High (20-40%); 3: High (40-80%); 4: Extremely High (>80%) |
| `water-stress-january` | Water stress in January | `bws_01_label` | -1: Arid and Low Water Use; 0: Low (<10%); 1: Low - Medium (10-20%); 2: Medium - High (20-40%); 3: High (40-80%); 4: Extremely High (>80%) |
| `water-depletion-august` | Water depletion in August | `bwd_08_label` | -1: Arid and Low Water Use; 0: Low (<5%); 1: Low - Medium (5-25%); 2: Medium - High (25-50%); 3: High (50-75%); 4: Extremely High (>75%) |

Colours: grey is category -1 (for example arid and low water use), dark grey is category -9999 (no data, except in groundwater table decline, where it is 'Insignificant Trend'), light grey a polygon with no value.

## Known limitations

- WRI's data dictionary lists a `month` column; the download has none. The month is in the column name instead (`bws_07_raw` is July).
- WRI states that Aqueduct risk indicators cannot be measured directly and have not been validated (README.xlsx, Cautions 1).

## Provenance

- Source: [WRI Aqueduct 4.0 data download](https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip), from the [data page](https://www.wri.org/data/aqueduct-global-maps-40-data).
- Processing: Built by [tools/build_data.py](https://github.com/portolan-mirrors/wri-aqueduct-4/blob/main/tools/build_data.py) from `aqueduct-4-0-water-risk-data.zip` (sha256 `bd3ed2bce88d6ff1b89191632ad134a2436e1e1d49599382f23a04d513624fc3`). Polygons from layer `baseline_monthly` of the FileGDB in the zip, attributes from the CSV of the same name (WRI's table of record), joined on `pfaf_id`. The CSV repeats 1 row exactly (key 353020); one copy of each is kept. 563 sub-basin polygons have no row in the CSV. They are kept, as in WRI's FileGDB layer, with null indicator columns. CSV rows for `pfaf_id` 353020 have no polygon in the FileGDB layer and are not in this file. 1246 invalid source polygons were repaired with DuckDB `ST_MakeValid`, keeping polygon parts only. Category columns (`*_cat`, `*_x_c`) are stored as INTEGER (WRI's CSV has DOUBLE or BIGINT; every value is whole). All other values, including WRI's -9999, 9999, -1 and 1 sentinels, are unchanged. Rows are in Hilbert order; the file has a `bbox` covering column (GeoParquet 1.1). The PMTiles carry 40 of the 147 columns (identifiers, the style categories and the category labels; the list is in the `pmtiles` asset description) and were built with tippecanoe -Z0 -z9 --simplification=10 --drop-smallest-as-needed --no-tile-stats.
- Updates: see [How this mirror stays current](https://github.com/portolan-mirrors/wri-aqueduct-4#how-this-mirror-stays-current).

## Citation

Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, and R. Van Beek. 2023. “Aqueduct 4.0: Updated decision-relevant global water risk indicators.” Technical Note. Washington, DC: World Resources Institute. Available online at: doi.org/10.46830/writn.23.00061.
