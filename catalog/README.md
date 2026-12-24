# WRI Aqueduct 4.0 water risk indicators

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/catalog.json) · [Source repository](https://github.com/portolan-mirrors/wri-aqueduct-4) · [Report a problem](https://github.com/portolan-mirrors/wri-aqueduct-4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/wri-aqueduct-4)

License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated by WRI in [LICENSE.txt](https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt). Attribution: World Resources Institute (WRI), Aqueduct 4.0.

Mirror of the [World Resources Institute (WRI)](https://www.wri.org/aqueduct) Aqueduct 4.0 global water risk indicators: baseline annual, baseline monthly and future (2030, 2050, 2080) projections for HydroBASINS level 6 sub-basins, as GeoParquet with PMTiles map tiles and data-driven styles. Converted from WRI's [data download](https://www.wri.org/data/aqueduct-global-maps-40-data) with values unchanged, under CC BY 4.0. Start with the [agent guide](AGENTS.md).

Aqueduct estimates where water is scarce, where floods and droughts threaten people, and where water quality and governance raise the risk for users of water. WRI publishes the indicators for every HydroBASINS level 6 sub-basin. Companies, investors and public agencies use them to compare water risk between places; WRI's [technical note](https://doi.org/10.46830/writn.23.00061) explains each indicator and its limits.

## Collections

| Collection | Rows | Docs |
|---|---|---|
| [Aqueduct 4.0 baseline annual water risk](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-annual/collection.json) | 68,506 | [README](baseline-annual/README.md) · [AGENTS.md](baseline-annual/AGENTS.md) |
| [Aqueduct 4.0 baseline monthly water risk](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/baseline-monthly/collection.json) | 16,395 | [README](baseline-monthly/README.md) · [AGENTS.md](baseline-monthly/AGENTS.md) |
| [Aqueduct 4.0 future annual water risk projections](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/future-annual/collection.json) | 16,395 | [README](future-annual/README.md) · [AGENTS.md](future-annual/AGENTS.md) |

Each collection has one GeoParquet file with every source column, a PMTiles file for maps and several styles. The three join on `pfaf_id`; see [AGENTS.md](AGENTS.md).

## Provenance

- Producer: [World Resources Institute](https://www.wri.org/aqueduct). Source: [Aqueduct 4.0 data download](https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip).
- Host: Portolan Mirrors (nissim@radiant.earth), from the [source repository](https://github.com/portolan-mirrors/wri-aqueduct-4).
- The mirror checks the WRI download each week; see [How this mirror stays current](https://github.com/portolan-mirrors/wri-aqueduct-4#how-this-mirror-stays-current).

## Citation

Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, and R. Van Beek. 2023. “Aqueduct 4.0: Updated decision-relevant global water risk indicators.” Technical Note. Washington, DC: World Resources Institute. Available online at: doi.org/10.46830/writn.23.00061.
