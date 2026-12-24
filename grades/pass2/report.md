# Grade pass 2: A

Graded: the local tree at commit 7bececb, with the published data files linked in at their relative paths so links, legends and tiles could be checked. rashid is clean, every query runs, and the one minor honesty gap is outweighed by seven A areas.

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | A | rashid 0 errors / 0 warnings; every column described with measured categories |
| Honesty | B | all claims checked agree; F1 has no adjacent check |
| Documentation | A | full READMEs and AGENTS at every level |
| Access | A | 17/17 queries on published URLs, cross-collection joins |
| Visuals | A | 12 described data-driven styles, legends match the data, three good thumbnails |
| Organization | A | three single-dataset collections |
| Maintenance | A | current `updated`, via links, contact, nav links, no broken links |
| Concision | A | no filler, README similarity at most 0.79 |

A requirements: all met (registry waived). A+ not awarded: `candid` not met.

## Findings

1. **F1 (minor, unsupported)** "`iav` has no category -1": true in the data but no check beside it. Fix: add a count query that returns 0.
2. **F2 (minor, missing)** no suggested or inappropriate uses section. Fix: add one grounded in the technical note's limitations.

## Not checked

The README.xlsx cautions, which are inside the zip. See [report.json](report.json). The collector's facts.json is a working file and is not committed.
