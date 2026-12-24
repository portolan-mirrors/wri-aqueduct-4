# WRI Aqueduct 4.0 water risk indicators: Portolan mirror

A [Portolan](https://www.portolan-sdi.org/) catalog of the [World Resources Institute](https://www.wri.org/aqueduct)
Aqueduct 4.0 water risk data, as GeoParquet sub-basin polygons with PMTiles map tiles,
data-driven styles and documentation.

- Catalog: <https://data.source.coop/portolan-mirrors/wri-aqueduct-4/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/wri-aqueduct-4>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/wri-aqueduct-4/catalog.json>
- Request: [portolan-data#54](https://github.com/portolan-sdi/portolan-data/issues/54)
- Contact: nissim@radiant.earth

| Collection | What it holds |
|---|---|
| `baseline-annual` | 13 indicators plus grouped and overall risk for 10 weighting schemes, 1979-2019, per sub-basin x province x aquifer |
| `baseline-monthly` | water stress, depletion and interannual variability per month, per HydroBASINS level 6 sub-basin |
| `future-annual` | 2030, 2050 and 2080 projections under SSP1-2.6, SSP3-7.0 and SSP5-8.5, per sub-basin |

## License

The data is © World Resources Institute, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) as WRI states in
[wri/Aqueduct40 LICENSE.txt](https://github.com/wri/Aqueduct40/blob/master/LICENSE.txt)
("This dataset is licensed in accordance with the terms of a creative commons license (CC BY 4.0)").
The technical note carries the same license. Cite:

> Kuzma, S., M.F.P. Bierkens, S. Lakshman, T. Luo, L. Saccoccia, E. H. Sutanudjaja, and R. Van Beek. 2023.
> "Aqueduct 4.0: Updated decision-relevant global water risk indicators." Technical Note. Washington, DC:
> World Resources Institute. [doi.org/10.46830/writn.23.00061](https://doi.org/10.46830/writn.23.00061).

The code in this repository is under the license in [LICENSE](LICENSE).

## How this mirror stays current

Aqueduct 4.0 is a fixed release. The [Sync workflow](.github/workflows/sync.yml) runs every
Tuesday with no person or agent involved:

1. **Probe** (4 requests, about 5 MB): `HEAD` the zip for its ETag, Last-Modified and size,
   read the WRI data page for the Aqueduct zip links on it, and hash the technical note and the
   pinned data dictionary. Compare with [`tools/upstream.json`](tools/upstream.json). Most weeks
   the run stops here.
2. **Rebuild**, only when the zip or a document changed: run `tools/build_data.py` on the new zip.
   Its count guards stop the run if the release no longer matches what the docs describe. Each
   collection's order-independent row hash is compared with [`tools/build_report.json`](tools/build_report.json);
   only collections whose rows changed are republished. The outgoing GeoParquet is checked against
   its `file:checksum` and archived as `versions/<date>.parquet` (never overwritten) before the new
   data, then the metadata, is uploaded with the org-wide OIDC role. A separate job commits the
   new metadata.
3. **New release**: if the data page links a different Aqueduct zip, the run fails and opens an
   issue. A new Aqueduct version gets a reviewed catalog version, not an automatic ingest.

A [Docs check](.github/workflows/docs-check.yml) runs every documented query against the bucket
each week, runs rashid on the published catalog, and opens an issue when either fails.

## Working on it

See [AGENTS.md](AGENTS.md) for the generators, the rebuild commands and the publish path, and
[docs/conformance.md](docs/conformance.md) for the validator gate.
