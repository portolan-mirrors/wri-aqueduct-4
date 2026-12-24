#!/usr/bin/env python3
"""Offline checks of tools/sync.py's change detection and state file.

No network: the probe itself is exercised by the scheduled workflow.

    python3 tests/test_sync.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import sync  # noqa: E402

state = json.loads((ROOT / "tools" / "upstream.json").read_text())
failures = []


def check(cond: bool, msg: str) -> None:
    print(("ok    " if cond else "FAIL  ") + msg)
    if not cond:
        failures.append(msg)


for key in ("zip", "data_page_zip_links", "documents", "synced", "checked"):
    check(key in state, f"upstream.json has {key}")
check(state["zip"]["url"] in state["data_page_zip_links"],
      "the mirrored zip is one of the links on the data page")

same = copy.deepcopy(state)
check(sync.compare(state, same) == (False, []), "an identical probe is no change")

for field, value in (("etag", "different"), ("last_modified", "2030-01-01T00:00:00Z"),
                     ("content_length", 1)):
    new = copy.deepcopy(state)
    new["zip"][field] = value
    check(sync.compare(state, new) == (True, []), f"a new {field} is a change")

new = copy.deepcopy(state)
new["documents"]["technical_note"]["sha256"] = "0" * 64
check(sync.compare(state, new)[0], "a changed technical note is a change")

new = copy.deepcopy(state)
link = "https://files.wri.org/aqueduct/aqueduct-5-0-water-risk-data.zip"
new["data_page_zip_links"].append(link)
check(sync.compare(state, new) == (False, [link]), "a new zip link is reported, not ingested")

new = copy.deepcopy(state)
new["data_page_zip_links"] = []
check(sync.compare(state, new) == (False, []), "a removed link alone is no change")

check(sync.ZIP_LINK.fullmatch(state["zip"]["url"]) is not None, "the link pattern matches the zip")

if failures:
    raise SystemExit(1)
