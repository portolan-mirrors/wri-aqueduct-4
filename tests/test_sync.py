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

import aqueduct as aq  # noqa: E402
import sync  # noqa: E402

state = json.loads((ROOT / "tools" / "upstream.json").read_text())
failures = []


def check(cond: bool, msg: str) -> None:
    print(("ok    " if cond else "FAIL  ") + msg)
    if not cond:
        failures.append(msg)


for key in ("zip", "data_page_zip_links", "documents", "synced", "checked"):
    check(key in state, f"upstream.json has {key}")
check(state["zip"]["url"] == aq.ZIP_URL, "upstream.json tracks the pinned zip")
check(len(state["zip"].get("sha256", "")) == 64, "upstream.json records the zip's sha256")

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
# A link no state can already hold.
link = "https://files.wri.org/aqueduct/test-" + "x" * 40 + ".zip"
new["data_page_zip_links"].append(link)
check(sync.compare(state, new) == (False, [link]), "a new zip link is reported, not ingested")

new = copy.deepcopy(state)
new["data_page_zip_links"] = []
check(sync.compare(state, new) == (False, []), "a removed link alone is no change")

new = copy.deepcopy(state)
new["data_page_zip_links"] = [link]
check(sync.compare(state, new) == (False, [link]),
      "a replacement link is reported even when the pinned zip leaves the page")
accepted = copy.deepcopy(new)
check(sync.compare(accepted, new) == (False, []), "once recorded, the replacement is no change")

check(sync.version_label("2026-12-24T21:57:00Z") == "2026-12-24T215700Z",
      "archive labels keep the time of day")

check(sync.ZIP_LINK.fullmatch(state["zip"]["url"]) is not None, "the link pattern matches the zip")

if failures:
    raise SystemExit(1)
