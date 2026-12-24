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
    accepted    -> a new link passed with --accept-new-links is recorded in
                   upstream.json (changed=metadata), not ingested.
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
       versions/<previous data sync time>.parquet, e.g.
       versions/2026-12-24T215700Z.parquet (never replaced with other bytes).
       If the bucket already serves the rebuilt file, an earlier run failed
       after its data upload: the archive it uploaded is verified instead.
    4. tools/make_catalog.py with the new files (sizes and checksums read
       only for the changed collections), then tools/thumbnail.py if a
       chiitiler server is up (all thumbnails replaced or none).

    On a failure catalog/, the build report and upstream.json are restored, so a retry
    sees the same change. `synced` in upstream.json is the metadata revision
    (every publish); `data_synced` is the last data change.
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
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aqueduct as aq  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
REPORT = ROOT / "tools" / "build_report.json"
CATALOG = ROOT / "catalog"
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


def generated_files() -> list[Path]:
    """The exact catalog files tools/make_catalog.py and tools/thumbnail.py
    write, named from tools/aqueduct.py. No globs: any other file in catalog/
    (a hand-written guide, an experiment) is never touched by a rollback.
    These files are generated, so restoring them loses no hand edit."""
    out = [CATALOG / "catalog.json", CATALOG / "README.md"]
    for s in aq.COLLECTIONS:
        d = CATALOG / s["id"]
        out += [d / "collection.json", d / "README.md", d / "thumbnail.png"]
        out += [d / "styles" / f"{st['id']}.json" for st in s["styles"]]
    return [p for p in out if p.exists()]


def version_label(stamp: str) -> str:
    """Archive label from a sync timestamp: 2026-12-24T21:57:00Z -> 2026-12-24T215700Z.

    Includes the time of day, so two data syncs on one date never share a key.
    """
    return stamp.replace(":", "")


def download(url: str, dest: Path) -> str | None:
    """Download url to dest and return its multihash, or None on 404."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with http(url) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return sha256_multihash(dest)


def same_rows(a: Path, b: Path) -> bool:
    """True when two GeoParquet files hold the same rows (bytes may differ)."""
    import build_data
    con = build_data.connect("4GB")
    return build_data.table_hash(con, a) == build_data.table_hash(con, b)


def archive_current(cid: str, label: str, stage: Path, rebuilt: Path) -> Path:
    """Download the published GeoParquet, verify it, stage it as a version.

    If the bucket already serves the rebuilt rows (an earlier run uploaded the
    data and failed before the metadata), the archive that run uploaded is
    fetched and verified instead, so the sync resumes. The rows are compared,
    not the bytes, since two builds of the same rows need not be byte-equal.
    """
    coll = json.loads((ROOT / "catalog" / cid / "collection.json").read_text())
    want = coll["assets"]["data"]["file:checksum"]
    dest = stage / cid / "versions" / f"{label}.parquet"
    got = download(f"{PUBLIC}/{cid}/{cid}.parquet", dest)
    if got == want:
        return dest
    if got is not None and same_rows(dest, rebuilt):
        print(f"{cid}: the bucket already serves the rebuilt rows; checking the archive "
              "an earlier run uploaded")
        got = download(f"{PUBLIC}/{cid}/versions/{label}.parquet", dest)
        if got == want:
            return dest
    raise SystemExit(f"{cid}: the published GeoParquet does not match collection.json "
                     f"({got} != {want}). Something else wrote to the bucket; stop.")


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
    to_record = [u for u in added if u in accepted]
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
        # Accepted links also need the next job, which records them.
        output(changed="probe" if (zip_changed or args.force or to_record) else "false")
        return 0
    if not (zip_changed or args.force or to_record):
        print("upstream unchanged; nothing to do")
        output(changed="false")
        return 0
    if args.dry_run:
        print("dry run: would " + ("rebuild all three collections from the zip"
                                   if zip_changed or args.force else
                                   f"record the accepted links {to_record}"))
        output(changed="false")
        return 0

    stamp = now()
    data_synced = old.get("data_synced", old["synced"])
    # `synced` is the metadata revision (the collections' `updated`): it
    # advances on every publish, so tools/check_sync.py can tell a newer
    # bucket from an older one. `data_synced` advances only with the data.
    new.update(checked=stamp, synced=stamp, data_synced=data_synced)
    new["zip"]["sha256"] = old["zip"].get("sha256")
    work = args.work.resolve()
    # Snapshot every file a sync can change, so a failure anywhere leaves the
    # checkout as it was and a retry sees the same change.
    saved = {path: path.read_text() for path in (REPORT, UPSTREAM)}
    snapshot = {p: p.read_bytes() for p in generated_files()}
    try:
        if not (zip_changed or args.force):
            print(f"recording the accepted links {to_record}; the zip is unchanged")
            UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
            subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py")], check=True)
            output(changed="metadata")
            return 0
        return rebuild(work, old, new, stamp, data_synced)
    except BaseException:
        for path, text in saved.items():
            path.write_text(text)
        # Only the generated files: a hand-written AGENTS.md or any other file
        # edited meanwhile is left alone.
        for path in generated_files():
            if path not in snapshot:
                path.unlink()
        for path, data in snapshot.items():
            if not path.exists() or path.read_bytes() != data:
                path.write_bytes(data)
        print("sync failed: the generated catalog files, tools/build_report.json and "
              "tools/upstream.json restored", file=sys.stderr)
        raise


def rebuild(work: Path, old: dict, new: dict, stamp: str, data_synced: str) -> int:
    old_report = json.loads(REPORT.read_text())
    # Always the current download, never a cached one: the probe described it.
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_data.py"), "--work", str(work),
                    "--fresh"], check=True)
    report = json.loads(REPORT.read_text())
    new["zip"]["sha256"] = report["_source"]["zip_sha256"]
    changed = [s["id"] for s in aq.COLLECTIONS
               if report[s["id"]]["row_hash"] != old_report[s["id"]]["row_hash"]]
    # Unchanged collections keep the report entry of the files the bucket
    # serves, with the zip they came from.
    for s in aq.COLLECTIONS:
        cid = s["id"]
        if cid not in changed:
            report[cid] = old_report[cid]
            report[cid].setdefault("source", old_report["_source"])
        else:
            report[cid]["source"] = report["_source"]
    REPORT.write_text(json.dumps(report, indent=1, default=str) + "\n")
    if not changed:
        print("upstream changed but every collection hashes the same; recording the check "
              "and refreshing the metadata (source and document checksums)")
        UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py")], check=True)
        output(changed="metadata")
        return 0

    new["data_synced"] = stamp
    stage = work / "stage-archive"
    data_stage = work / "stage-data"
    for d in (stage, data_stage):
        if d.exists():
            shutil.rmtree(d)
    label = version_label(data_synced)
    archive_args = []
    for cid in changed:
        path = archive_current(cid, label, stage, work / "publish" / cid / f"{cid}.parquet")
        archive_args += ["--archive", f"{cid}:{label}:{path}"]
    UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
    catalog = [sys.executable, str(ROOT / "tools" / "make_catalog.py"),
               "--data-dir", str(work / "publish"), "--refresh", ",".join(changed)]
    subprocess.run(catalog + archive_args, check=True)
    thumb = subprocess.run([sys.executable, str(ROOT / "tools" / "thumbnail.py"),
                            "--data-dir", str(work / "publish"), "--only", ",".join(changed)])
    if thumb.returncode != 0:
        print("thumbnail render failed or no server; the previous thumbnails stay")
    # Regenerate either way: thumbnail.py replaces all images or none, and
    # the archives recorded above are kept from collection.json.
    subprocess.run(catalog, check=True)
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
