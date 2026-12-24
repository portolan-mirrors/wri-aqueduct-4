# Grade pass 1: D

Graded: the local tree at commit f04778b. Findings F1-F6 were fixed in f4d3a7f.

Two contradicted statements in the generated READMEs (the national-value list and the PMTiles column note) trigger the honesty cap; every other area is A or B.

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | A | rashid 0 errors / 0 warnings; every column described with measured categories |
| Honesty | D | F1, F2 contradicted; F4, F5 drift-prone counts |
| Documentation | A | full READMEs and AGENTS at every level; F6 grammar slip |
| Access | A | 15/15 queries on published URLs, cross-collection joins, bbox point query |
| Visuals | B | style JSON lacks descriptions (F3); legend check not run locally |
| Organization | A | three single-dataset collections, short ids |
| Maintenance | B | data hrefs not present in the local tree (F7) |
| Concision | A | no filler, README similarity at most 0.78 |

A requirements: all met (registry waived). A+ not awarded: `candid` not met, `experience` unknown.

## Findings

1. **F1 (invented, contradicted)** "national values (for example `rri`, `udw`, `usa`, `ucw`)": udw and usa vary within 201/202 of 228 countries. Fix: name only rri and ucw.
2. **F2 (invented, contradicted)** "The PMTiles carry a subset of the columns (identifiers and labels)": tiles also carry category columns. Fix: generate the note from tile_columns.
3. **F3 (minor)** style JSON has no `metadata.description`. Fix: write it.
4. **F4 (minor, drift-prone)** hand-written "9,831 of the 60,240". Fix: drop or generate.
5. **F5 (minor, drift-prone)** "563" and "most are in Greenland" in AGENTS without an adjacent query. Fix: add the query.
6. **F6 (minor)** "Aqueduct 4.0 the 13 baseline…", "repeats 1 rows". Fix the template.
7. **F7 (minor)** six data hrefs 404 locally (bucket-only by design; HEAD on the published URLs matches file:size). Fix: grade with the files present.

## Not checked

README.xlsx cautions (inside the zip). Legend and PMTiles header checks need the data files in the tree. Details: [report.json](report.json). The collector's facts.json and document snapshots are working files, not committed.
