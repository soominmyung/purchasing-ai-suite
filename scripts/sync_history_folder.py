"""
Keep the pipeline's history store in step with the company's shared history folder.

Meant to run on a machine that can see the network drive (the always-on SAP server), on a
schedule with Windows Task Scheduler: nightly at 23:00, the hour the stock snapshot is taken, so
that an analysis has the stock and the history as of the same night. The sync is not continuous:
a document saved in the folder during the day is in the store from that night's run. It walks
every subfolder, compares each PDF's fingerprint with what the store holds, and sends only what
changed:

  new file      -> added
  changed file  -> its earlier version replaced
  deleted file  -> removed

How the folder is organised (by year, by supplier, ...) does not matter; each document's
header decides what it is about. The folder path is kept as the document's name, shown in
the report's "Referenced Documents", and a header that disagrees with a supplier folder is
reported as a warning.

Deletions are held back when they would remove more than half of the documents on file,
which is what a disconnected or empty drive looks like; pass --allow-mass-delete when that
is really intended.

  python scripts/sync_history_folder.py --root "Z:/Purchasing/History" --api https://<service>/api/ingest
      (API key from the PURCHASING_API_KEY environment variable)
  python scripts/sync_history_folder.py --root <folder> --local      (write to this machine's store)
  add --dry-run to list what would change without changing anything

Every run is also recorded, one row per file, in a CSV for the year (history_sync_<year>.csv, in
the run-records folder unless --log-dir names another, which may be the shared folder itself):
what was added, replaced or removed, what failed and why, the stored documents that carry a
warning, and the files that are not PDFs and so were not read. A scheduled run shows its output to nobody, so this file is where
the result of a sync is looked up. --no-log turns it off.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import socket
import sys
from datetime import datetime
from pathlib import Path

MASS_DELETE_SHARE = 0.5

DEFAULT_LOG_DIR = Path(__file__).resolve().parent.parent / "runs"
LOG_NAME = re.compile(r"history_sync_\d{4}\.csv", re.IGNORECASE)
LOG_FIELDS = ["time", "path", "result", "supplier", "items", "date", "message", "modified", "ip"]
# Files a shared folder holds that are not documents
NOT_DOCUMENTS = {"thumbs.db", "desktop.ini", ".ds_store"}


def scan(root: Path) -> dict[str, tuple[Path, str]]:
    """Every PDF under root: path inside the folder (with / separators) -> (file, fingerprint)."""
    found = {}
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.suffix.lower() == ".pdf" and not f.name.startswith("~$"):
            found[f.relative_to(root).as_posix()] = (f, hashlib.sha256(f.read_bytes()).hexdigest())
    return found


def not_read(root: Path) -> dict[str, Path]:
    """Every other file under root: path inside the folder -> file. Only PDFs are read, so a
    document saved as a Word file is left out; the log says so. Office lock files, system files
    and the log itself are not counted."""
    found = {}
    for f in sorted(root.rglob("*")):
        name = f.name.lower()
        if (f.is_file() and f.suffix.lower() != ".pdf" and not name.startswith(("~$", "."))
                and name not in NOT_DOCUMENTS and not LOG_NAME.fullmatch(name)):
            found[f.relative_to(root).as_posix()] = f
    return found


def _own_address() -> str:
    """The address of the machine running the sync. Who saved a file in the shared folder cannot
    be told from the folder; the file's own modified time is recorded beside it."""
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return ""


class SyncLog:
    """What each sync did, one row per file, in a CSV for the year that opens in Excel. A file
    that fails or is not read is tried again on every run, as it never entered the store, and is
    recorded again each time, and so is a stored document that carries a warning: each stays in
    view until someone corrects or removes it."""

    def __init__(self, folder: Path | None):
        self.folder, self.rows, self.ip = folder, [], _own_address()

    def add(self, path: str, result: str, message: str = "", header: dict | None = None,
            file: Path | None = None) -> None:
        header = header or {}
        try:
            modified = f"{datetime.fromtimestamp(file.stat().st_mtime):%Y-%m-%d %H:%M:%S}" if file else ""
        except OSError:
            modified = ""
        items = header.get("items") or header.get("item_codes") or ""
        self.rows.append({
            "time": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "path": path, "result": result,
            "supplier": header.get("supplier") or "",
            "items": ", ".join(items) if isinstance(items, list) else str(items),
            "date": header.get("date") or "", "message": message or "", "modified": modified, "ip": self.ip})

    def write(self) -> Path | None:
        """Append this run's rows; returns the file written, or None when there is nothing to
        write or the file cannot be written (open in Excel, folder not reachable). The sync has
        been carried out either way."""
        if not self.folder or not self.rows:
            return None
        path = self.folder / f"history_sync_{datetime.now():%Y}.csv"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            new = not path.exists()
            with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
                if new:
                    w.writeheader()
                w.writerows(self.rows)
        except OSError as e:
            print(f"  The log could not be written ({e}). The sync itself was carried out.")
            return None
        return path


class LocalStore:
    """Writes straight to this machine's store (for testing, or when the API runs here)."""

    def __init__(self):
        sys.path.append(str(Path(__file__).resolve().parent.parent))
        from services import history_folder
        from utils.pdf_utils import extract_text_from_pdf
        self.hf, self.extract = history_folder, extract_text_from_pdf

    def held(self) -> dict[str, dict]:
        return self.hf.folder_documents()

    def put(self, path: str, file: Path, fp: str) -> dict:
        try:
            return self.hf.store_folder_document(self.extract(file), path, fp)
        except Exception as e:  # a PDF that cannot be read is reported and the rest of the sync goes on
            return {"path": path, "ok": False, "error": str(e)}

    def delete(self, path: str) -> dict:
        return {"ok": True, "removed": self.hf.remove_folder_document(path)}


class ApiStore:
    """Talks to the deployed pipeline's ingest API."""

    def __init__(self, base: str, key: str | None):
        import requests
        self.http, self.base = requests.Session(), base.rstrip("/")
        if key:
            self.http.headers["X-API-Key"] = key

    def held(self) -> dict[str, dict]:
        r = self.http.get(f"{self.base}/history/folder", timeout=60)
        r.raise_for_status()
        return r.json()["documents"]

    def put(self, path: str, file: Path, fp: str) -> dict:
        with open(file, "rb") as fh:
            r = self.http.put(f"{self.base}/history/folder", data={"path": path},
                              files={"file": (file.name, fh, "application/pdf")}, timeout=300)
        r.raise_for_status()
        return r.json()

    def delete(self, path: str) -> dict:
        r = self.http.delete(f"{self.base}/history/folder", params={"path": path}, timeout=60)
        r.raise_for_status()
        return r.json()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="top of the shared history folder")
    target = ap.add_mutually_exclusive_group(required=True)
    target.add_argument("--api", help="base URL of the ingest API, e.g. https://<service>/api/ingest")
    target.add_argument("--local", action="store_true", help="write to this machine's store")
    ap.add_argument("--dry-run", action="store_true", help="list changes without making them")
    ap.add_argument("--allow-mass-delete", action="store_true")
    ap.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR),
                    help="folder of the yearly log, history_sync_<year>.csv (default: the run-records folder)")
    ap.add_argument("--no-log", action="store_true", help="keep no log of this run")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        raise SystemExit(f"Folder not found or not reachable: {root}")
    store = LocalStore() if args.local else ApiStore(args.api, os.environ.get("PURCHASING_API_KEY"))

    local, held = scan(root), store.held()
    to_add = [p for p in local if p not in held]
    to_replace = [p for p in local if p in held and held[p].get("fingerprint") != local[p][1]]
    to_delete = [p for p in held if p not in local]
    print(f"{datetime.now():%Y-%m-%d %H:%M}  {root}: {len(local)} files, {len(held)} held  ->  "
          f"{len(to_add)} new, {len(to_replace)} changed, {len(to_delete)} deleted")

    held_back = ""
    if held and len(to_delete) > MASS_DELETE_SHARE * len(held) and not args.allow_mass_delete:
        held_back = (f"Holding back {len(to_delete)} deletions (over {MASS_DELETE_SHARE:.0%} of documents on file). "
                     "Check the drive is connected; rerun with --allow-mass-delete if this is intended.")
        print(f"  {held_back}")
        to_delete = []

    if args.dry_run:
        for label, paths in (("new", to_add), ("changed", to_replace), ("deleted", to_delete)):
            for p in paths:
                print(f"  [{label}] {p}")
        return

    log = SyncLog(None if args.no_log else Path(args.log_dir))
    if held_back:
        log.add("", "held back", held_back)
    failures, warnings = [], []
    for p in to_add + to_replace:
        result = store.put(p, *local[p])
        action = "replaced" if p in to_replace else "added"
        if not result.get("ok"):
            failures.append(f"{p}: {result.get('error')}")
            log.add(p, "failed", str(result.get("error") or ""), file=local[p][0])
            continue
        log.add(p, action, header=result, file=local[p][0])
        about = result.get("supplier") or "-"
        print(f"  {action:<8} {p}  (supplier {about}, "
              f"items {', '.join(result.get('items') or result.get('item_codes') or []) or '-'})")
    for p in to_delete:
        store.delete(p)
        print(f"  removed  {p}")
        log.add(p, "removed")
    # Stored documents that need a look as the store now stands (filed in a folder named after
    # another supplier, a supplier written in the less usual of two similar ways), whether they
    # came in on this run or an earlier one
    this_run = {r["path"]: r for r in log.rows if r["result"] in ("added", "replaced")}
    for p, d in store.held().items():
        if not d.get("warning"):
            continue
        warnings.append(f"{p}: {d['warning']}")
        if p in this_run:
            this_run[p]["message"] = d["warning"]
        else:
            log.add(p, "warning", d["warning"], header=d, file=local[p][0] if p in local else None)
    for w in warnings:
        print(f"  WARNING  {w}")
    for f_ in failures:
        print(f"  FAILED   {f_}")
    others = not_read(root)
    for p, f in others.items():
        log.add(p, "not read", "Not a PDF: only PDFs are read. Save the document as a PDF.", file=f)
    written = log.write()
    print(json.dumps({"added": len(to_add), "replaced": len(to_replace), "removed": len(to_delete),
                      "warnings": len(warnings), "failed": len(failures), "not_read": len(others)}))
    if written:
        print(f"  log: {written}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
