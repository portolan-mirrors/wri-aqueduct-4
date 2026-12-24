#!/usr/bin/env python3
"""Run every ```sql block in catalog/**/*.md and fail on an error or no rows.

The queries read the published URLs. Set QUERY_DATA_DIR to a local build
(for example ../wri-aqueduct-4-work/publish) to run them against local files
before publishing; the public base URL is then rewritten to that directory.

Marker before a fence, on its own line:
    <!-- query: no-rows -->   the query may return no rows
Some docs also make claims of the form "this returns 0"; a block whose
first result cell is 0 is accepted only when the prose just before the
fence says "returns 0".

Skips (exit 0) when duckdb is not installed, so the light CI job still runs
the structural gates; the scheduled docs-check workflow installs it.

    python3 tests/test_queries.py
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = "https://data.source.coop/portolan-mirrors/wri-aqueduct-4/"
FENCE = re.compile(r"```sql\n(.*?)```", re.S)

try:
    import duckdb
except ImportError:
    print("skip  duckdb is not installed")
    raise SystemExit(0)


def blocks():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        text = md.read_text()
        for m in FENCE.finditer(text):
            before = text[:m.start()].rstrip().splitlines()[-1:] or [""]
            yield md.relative_to(ROOT), m.group(1), before[0]


def main() -> int:
    local = os.environ.get("QUERY_DATA_DIR")
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
    failures = 0
    n = 0
    for path, sql, before in blocks():
        n += 1
        if local:
            sql = sql.replace(PUBLIC, str(Path(local).resolve()) + "/")
        try:
            # DuckDB parses the block itself, so a ';' inside a string or a
            # comment is fine; the result is that of the last statement.
            rows = None
            for stmt in con.extract_statements(sql):
                rows = con.execute(stmt).fetchall()
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL  {path}: {exc}".splitlines()[0])
            failures += 1
            continue
        if not rows and "query: no-rows" not in before:
            print(f"FAIL  {path}: no rows\n{sql}")
            failures += 1
            continue
        zero = "returns 0" in before
        if zero and rows[0][0] != 0:
            print(f"FAIL  {path}: the prose says this returns 0, it returned {rows[0][0]}")
            failures += 1
            continue
        # A single count that comes back 0 is an empty result in disguise.
        if not zero and len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] in (0, None):
            print(f"FAIL  {path}: the single value is {rows[0][0]}; mark it 'returns 0' "
                  "if that is the documented answer")
            failures += 1
            continue
        print(f"ok    {path}: {len(rows)} row(s), first {rows[0] if rows else None}")
    print(f"{n} queries, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
