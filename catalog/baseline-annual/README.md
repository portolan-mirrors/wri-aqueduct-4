# Aqueduct 4.0 baseline annual water risk

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/collection.json) · [Source repository](https://github.com/portolan-mirrors/wri-aqueduct-4) · [Report a problem](https://github.com/portolan-mirrors/wri-aqueduct-4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/wri-aqueduct-4)

License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated by WRI in [LICENSE.txt](https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt). Attribution: World Resources Institute (WRI), Aqueduct 4.0.

[World Resources Institute (WRI)](https://www.wri.org/aqueduct) Aqueduct 4.0 the 13 baseline water risk indicators and the grouped and overall water risk scores for 10 industry weighting schemes, at annual time step, for the current baseline (1979-2019). Each of the 68,506 rows is the union of a HydroBASINS level 6 sub-basin, a GADM level-1 province and a WHYMAP groundwater aquifer, so one sub-basin is split wherever a province or aquifer boundary crosses it. GeoParquet with a PMTiles copy for maps, converted from WRI's [Aqueduct 4.0 data download](https://www.wri.org/data/aqueduct-global-maps-40-data) with every value unchanged. Methods are in the [technical note](https://doi.org/10.46830/writn.23.00061) and the columns in WRI's [data dictionary](https://github.com/wri/Aqueduct40/blob/master/data_dictionary_water-risk-atlas.md). Read the [agent guide](AGENTS.md) before you query: -9999 means no data in most numeric columns, but not in all.

## What the data describes

Aqueduct is WRI's global water risk framework. Each indicator is computed from the PCR-GLOBWB 2 global hydrological model or from a published source dataset, then mapped to a 0-5 score and five categories with WRI's thresholds ([technical note](https://doi.org/10.46830/writn.23.00061), section "Indicators"). The file has 68,506 rows (`table:row_count` in [collection.json](collection.json)). WRI's technical note is dated August 2023; the zip was last modified upstream on 2023-08-07.

## Columns

| Columns | Meaning |
|---|---|
| `string_id`, `aq30_id` | Keys of the polygon (unique) |
| `pfaf_id`, `gid_0`, `gid_1`, `aqid`, `name_0`, `name_1`, `area_km2` | Sub-basin, country, province and aquifer the polygon belongs to |
| `<ind>_raw`, `<ind>_score`, `<ind>_cat`, `<ind>_label` | One family per indicator below |
| `w_awr_<weights>_<group>_{raw,score,cat,label}` and `..._tot_weight_fraction` | Grouped (`qan`, `qal`, `rrr`) and overall (`tot`) risk for each weighting scheme |

| `<ind>` | Indicator | Group | Raw value |
|---|---|---|---|
| `bws` | Baseline water stress | Physical risk quantity | ratio of total water demand (gross withdrawal) to available renewable surface and groundwater supply, as a fraction (0.4 = 40%). 1 marks arid and low water use sub-basins (category -1); 9999 occurs only in category 4 |
| `bwd` | Baseline water depletion | Physical risk quantity | ratio of total water consumption to available blue water, as a fraction. 1 marks arid and low water use sub-basins (category -1); 9999 occurs only in category 4 |
| `iav` | Interannual variability | Physical risk quantity | coefficient of variation (standard deviation divided by mean) of available water between years, unitless |
| `sev` | Seasonal variability | Physical risk quantity | coefficient of variation of the average available water of the 12 months within a year, unitless |
| `gtd` | Groundwater table decline | Physical risk quantity | average decline of the groundwater table, 1990-2014, in cm/year (negative = rising). Where the trend is not significant, score and category are -9999 with label 'Insignificant Trend' and the raw column holds the measured trend or -9999 (9,831 of the 60,240 such rows) |
| `rfr` | Riverine flood risk | Physical risk quantity | share of the population expected to be affected by riverine flooding in an average year, as a fraction (0.01 = 1 in 100), accounting for flood protection |
| `cfr` | Coastal flood risk | Physical risk quantity | share of the population expected to be affected by coastal flooding in an average year, as a fraction. 0 with label 'No Risk' (category -1) where there is no coastal flood hazard |
| `drr` | Drought risk | Physical risk quantity | drought risk index from 0 to 1 (hazard x exposure x vulnerability, after Carrao et al. 2016, period 2000-2014) |
| `ucw` | Untreated connected wastewater | Physical risk quality | share of domestic wastewater that is connected to a sewerage system and not treated to at least primary level, as a fraction. -1 with label 'No to Low Wastewater Collected' (category -1) |
| `cep` | Coastal eutrophication potential | Physical risk quality | indicator of coastal eutrophication potential (ICEP) in kg C-equivalent per km2 per day; above 0 means nitrogen or phosphorus in excess of silica |
| `udw` | Unimproved/no drinking water | Regulatory and reputational risk | share of the population using unimproved or surface drinking water, as a fraction |
| `usa` | Unimproved/no sanitation | Regulatory and reputational risk | share of the population using unimproved sanitation or open defecation, as a fraction |
| `rri` | Peak RepRisk country ESG risk index | Regulatory and reputational risk | peak RepRisk country ESG risk index for the country, from 0 to 100 |

Weighting schemes `<weights>`: `def` Default, `agr` Agriculture, `che` Chemicals, `con` Construction Materials, `elp` Electric Power, `fnb` Food & Beverage, `min` Mining, `ong` Oil & Gas, `smc` Semiconductor, `tex` Textile.

Every column has a description in `table:columns` in [collection.json](collection.json). Each indicator comes as four columns: `raw` (the value in its own unit), `score` (0-5), `cat` (integer category) and `label` (the category name with its thresholds).

## Quick start

```sql
INSTALL spatial; LOAD spatial;
-- Countries with the largest area at extremely high baseline water stress (category 4)
SELECT name_0, round(sum(area_km2)) AS km2_extremely_high
FROM read_parquet('https://data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/baseline-annual.parquet')
WHERE bws_cat = 4
GROUP BY name_0
ORDER BY km2_extremely_high DESC
LIMIT 5;
```

## Map styles

| Style | Shows | Column | Categories in the data (`category: label`) |
|---|---|---|---|
| `water-stress` (default) | Baseline water stress | `bws_label` | -9999: No Data; -1: Arid and Low Water Use; 0: Low (<10%); 1: Low - Medium (10-20%); 2: Medium - High (20-40%); 3: High (40-80%); 4: Extremely High (>80%) |
| `overall-water-risk` | Overall water risk (default weights) | `w_awr_def_tot_label` | -9999: No data; 0: Low (0-1); 1: Low - Medium (1-2); 2: Medium - High (2-3); 3: High (3-4); 4: Extremely High (4-5) |
| `riverine-flood-risk` | Riverine flood risk | `rfr_label` | -9999: No Data; 0: Low (0 to 1 in 1,000); 1: Low - Medium (1 in 1,000 to 2 in 1,000); 2: Medium - High (2 in 1,000 to 6 in 1,000); 3: High (6 in 1,000 to 1 in 100); 4: Extremely High (more than 1 in 100) |
| `drought-risk` | Drought risk | `drr_label` | -9999: No Data; 0: Low (0.0-0.2); 1: Low - Medium (0.2-0.4); 2: Medium (0.4-0.6); 3: Medium - High (0.6-0.8); 4: High (0.8-1.0) |
| `groundwater-table-decline` | Groundwater table decline | `gtd_label` | -9999: Insignificant Trend; 0: Low (<0 cm/y); 1: Low - Medium (0-2 cm/y); 2: Medium - High (2-4 cm/y); 3: High (4-8 cm/y); 4: Extremely High (>8 cm/y) |

Colours: grey is category -1 (for example arid and low water use), dark grey is category -9999 (no data, except in groundwater table decline, where it is 'Insignificant Trend'), light grey a polygon with no value.

## Known limitations

- WRI states that Aqueduct risk indicators cannot be measured directly and have not been validated (README.xlsx in the download, Cautions 1).
- Aqueduct does not model inter-basin transfers (README.xlsx, Cautions 2).
- Groundwater table decline, the flood, drought, water quality and regulatory indicators were not recomputed for 4.0; they carry Aqueduct 3.0 values (data dictionary, 'Last Update').
- Several indicators are national values (for example `rri`, `udw`, `usa`, `ucw`) spread over every polygon of a country; the technical note gives each indicator's source resolution.
- The data dictionary lists `_cat` as integer; the CSV stores it as a decimal. This mirror casts it to INTEGER.

## Provenance

- Source: [WRI Aqueduct 4.0 data download](https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip), from the [data page](https://www.wri.org/data/aqueduct-global-maps-40-data).
- Processing: Built by [tools/build_data.py](https://github.com/portolan-mirrors/wri-aqueduct-4/blob/main/tools/build_data.py) from `aqueduct-4-0-water-risk-data.zip` (sha256 `bd3ed2bce88d6ff1b89191632ad134a2436e1e1d49599382f23a04d513624fc3`). Polygons from layer `baseline_annual` of the FileGDB in the zip, attributes from the CSV of the same name (WRI's table of record), joined on `aq30_id`. The CSV repeats 4 rows exactly (all for sub-basin 353020); one copy of each is kept. 12 polygons are empty in the FileGDB itself; their rows are kept with an empty MULTIPOLYGON and a null `bbox`. 1531 invalid source polygons were repaired with DuckDB `ST_MakeValid`, keeping polygon parts only. Category columns (`*_cat`, `*_x_c`) are stored as INTEGER (WRI's CSV has DOUBLE or BIGINT; every value is whole). All other values, including WRI's -9999, 9999, -1 and 1 sentinels, are unchanged. Rows are in Hilbert order; the file has a `bbox` covering column (GeoParquet 1.1). The PMTiles carry a subset of the columns (identifiers and labels) and were built with tippecanoe -Z0 -z9 --simplification=10 --drop-smallest-as-needed --no-tile-stats.
- Updates: see [How this mirror stays current](https://github.com/portolan-mirrors/wri-aqueduct-4#how-this-mirror-stays-current).

## Citation

Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, and R. Van Beek. 2023. “Aqueduct 4.0: Updated decision-relevant global water risk indicators.” Technical Note. Washington, DC: World Resources Institute. Available online at: doi.org/10.46830/writn.23.00061.
