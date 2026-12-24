#!/usr/bin/env python3
"""Keep the mirror in step with WRI's Aqueduct 4.0 download.

Aqueduct 4.0 is a fixed release (WRI: "This dataset is static. A new Aqueduct
version needs a new catalog version", portolan-data#54). So the job is cheap
and mostly does nothing:

probe (every run, 4 requests, about 5 MB)
    HEAD the zip (ETag, Last-Modified, Content-Length), GET the WRI data page
    to list the Aqueduct zip links on it, and hash the technical note and the
    pinned data dictionary. Compare with tools/upstream.json.

    unchanged   -> exit 0, changed=false.
    zip changed -> changed=probe; the rebuild step runs.
    new link    -> a different Aqueduct zip is offered on the data page, which
                   means a new release. It is never ingested automatically:
                   the run fails so the report job opens an issue, and a person
                   decides on a new catalog version.

rebuild (only when the zip changed, or with --force)
    1. tools/build_data.py into the work dir (download, convert, tile). Its
       guards stop the run when the new zip's counts differ from
       tools/aqueduct.py EXPECTED, so a changed release is reviewed by a person.
    2. Compare each collection's order-independent row hash with the one in
       tools/build_report.json. Equal hashes: the zip was re-uploaded without
       a data change, or only a document changed. Record the check in
       upstream.json, regenerate the metadata (document checksums) and
       publish no data (changed=metadata).
    3. For each changed collection, download the current published GeoParquet,
       check it against the file:checksum in collection.json, and stage it as
       versions/<previous sync date>.parquet (never overwritten).
    4. tools/make_catalog.py with the new files, then tools/thumbnail.py if a
       chiitiler server is up (else the previous thumbnail stays).
    5. Stage the files to publish, hard-linked: archives under
       <work>/stage-archive, the changed collections' new GeoParquet and
       PMTiles under <work>/stage-data. The workflow uploads the archives
       first, the new data next and the metadata last.

    python3 tools/sync.py --probe-only           # what changed upstream
    python3 tools/sync.py --work ../wri-aqueduct-4-work [--force] [--dry-run]

In GitHub Actions it writes `changed=` to $GITHUB_OUTPUT: `false` (nothing to
do), `probe` (from --probe-only: run the rebuild), `metadata` (publish and
commit metadata only) or `true` (publish archives, data and metadata).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aqueduct as aq  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
REPORT = ROOT / "tools" / "build_report.json"
PUBLIC = "https://data.source.coop/portolan-mirrors/wri-aqueduct-4"
ZIP_LINK = re.compile(r"https://files\.wri\.org/aqueduct/[A-Za-z0-9._-]+\.zip")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http(url: str, method: str = "GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": aq.USER_AGENT})
    return urllib.request.urlopen(req, timeout=120)


def probe() -> dict:
    with http(aq.ZIP_URL, "HEAD") as r:
        h = r.headers
        lm = dt.datetime.strptime(h["Last-Modified"], "%a, %d %b %Y %H:%M:%S %Z")
        zip_state = {"url": aq.ZIP_URL, "etag": h["ETag"].strip('"'),
                     "last_modified": lm.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "content_length": int(h["Content-Length"])}
    with http(aq.DATA_PAGE) as r:
        page = r.read().decode("utf-8", "replace")
    links = sorted(set(ZIP_LINK.findall(page)))
    # The two small documents the collections carry as metadata assets,
    # hashed so their file:checksum stays true.
    docs = {}
    for name, url in (("technical_note", aq.TECH_NOTE_URL), ("data_dictionary", aq.DICTIONARY_RAW)):
        with http(url) as r:
            body = r.read()
        docs[name] = {"url": url, "content_length": len(body),
                      "sha256": hashlib.sha256(body).hexdigest()}
    return {"zip": zip_state, "data_page_zip_links": links, "documents": docs}


def output(**kv) -> None:
    gh = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if gh:
            with open(gh, "a") as f:
                f.write(f"{k}={v}\n")


def compare(old: dict, new: dict) -> tuple[bool, list[str]]:
    """(zip changed, new zip links on the data page)."""
    keys = ("etag", "last_modified", "content_length")
    zip_changed = any(old["zip"][k] != new["zip"][k] for k in keys)
    # A changed document only needs new metadata, which a rebuild also
    # writes, so it counts as a change too.
    zip_changed = zip_changed or old.get("documents") != new["documents"]
    added = [u for u in new["data_page_zip_links"] if u not in old["data_page_zip_links"]]
    return zip_changed, added


def sha256_multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def archive_current(cid: str, label: str, stage: Path) -> Path:
    """Download the published GeoParquet, verify it, stage it as a version."""
    coll = json.loads((ROOT / "catalog" / cid / "collection.json").read_text())
    want = coll["assets"]["data"]["file:checksum"]
    dest = stage / cid / "versions" / f"{label}.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with http(f"{PUBLIC}/{cid}/{cid}.parquet") as r, dest.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    got = sha256_multihash(dest)
    if got != want:
        raise SystemExit(f"{cid}: the published GeoParquet does not match collection.json "
                         f"({got} != {want}). Something else wrote to the bucket; stop.")
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--probe-only", action="store_true")
    ap.add_argument("--work", type=Path, default=ROOT.parent / "wri-aqueduct-4-work")
    ap.add_argument("--force", action="store_true", help="rebuild even if the zip is unchanged")
    ap.add_argument("--dry-run", action="store_true", help="report and stop before building")
    ap.add_argument("--accept-new-links", default="",
                    help="comma-separated zip links to record as seen without ingesting them")
    args = ap.parse_args()

    old = json.loads(UPSTREAM.read_text())
    new = probe()
    zip_changed, added = compare(old, new)
    accepted = {u for u in args.accept_new_links.split(",") if u}
    unreviewed = [u for u in added if u not in accepted]
    print(json.dumps({"previous": old["zip"], "now": new["zip"], "zip_changed": zip_changed,
                      "new_zip_links": added}, indent=1))
    if unreviewed:
        print("A new Aqueduct download is linked from the WRI data page:\n  " +
              "\n  ".join(unreviewed) +
              "\nThat is a new release and needs a reviewed catalog version. Nothing is "
              "ingested. Rerun with --accept-new-links to record it as seen.", file=sys.stderr)
        output(changed="false")
        return 2
    if args.probe_only:
        output(changed="probe" if (zip_changed or args.force) else "false")
        return 0
    if not (zip_changed or args.force) and not accepted:
        print("upstream unchanged; nothing to do")
        output(changed="false")
        return 0
    if args.dry_run:
        print("dry run: would rebuild all three collections from the zip")
        output(changed="false")
        return 0

    work = args.work.resolve()
    old_report = json.loads(REPORT.read_text())
    # A changed zip is downloaded fresh.
    src = work / "src" / Path(aq.ZIP_URL).name
    if zip_changed and src.exists():
        src.unlink()
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_data.py"), "--work", str(work)],
                   check=True)
    report = json.loads(REPORT.read_text())
    changed = [s["id"] for s in aq.COLLECTIONS
               if report[s["id"]]["row_hash"] != old_report[s["id"]]["row_hash"]]
    new["synced"] = now() if changed else old["synced"]
    new["checked"] = now()
    if not changed:
        print("upstream changed but every collection hashes the same; recording the check "
              "and refreshing the metadata (document checksums)")
        # Keep the provenance of the published files: the old report stays.
        REPORT.write_text(json.dumps(old_report, indent=1) + "\n")
        UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py")], check=True)
        output(changed="metadata")
        return 0

    stage = work / "stage-archive"
    data_stage = work / "stage-data"
    for d in (stage, data_stage):
        if d.exists():
            shutil.rmtree(d)
    label = old["synced"][:10]
    for cid in changed:
        archive_current(cid, label, stage)
    UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
    archive_args = []
    for cid in changed:
        archive_args += ["--archive", f"{cid}:{label}:{stage / cid / 'versions' / (label + '.parquet')}"]
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py"),
                    "--data-dir", str(work / "publish"), *archive_args], check=True)
    thumb = subprocess.run([sys.executable, str(ROOT / "tools" / "thumbnail.py"),
                            "--data-dir", str(work / "publish"), "--only", ",".join(changed)])
    if thumb.returncode == 0:
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py"),
                        "--data-dir", str(work / "publish")], check=True)
    else:
        print("thumbnail render failed or no server; the previous thumbnails stay")
    for cid in changed:
        for name in (f"{cid}.parquet", f"{cid}.pmtiles"):
            dest = data_stage / cid / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.link(work / "publish" / cid / name, dest)
    print(f"staged {', '.join(changed)}: archives in {stage}, new files in {data_stage}")
    output(changed="true", collections=",".join(changed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
