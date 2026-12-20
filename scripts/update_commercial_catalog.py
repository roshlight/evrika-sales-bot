"""Validate/diff or atomically publish a reviewed full commercial catalog.

No fetch, checkout or client notifications occur. The sync candidate can renew
unchanged approved public prices using corroborated source evidence.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.commercial.catalog import CatalogError, DEFAULT_CATALOG, validate_catalog  # noqa: E402
from scripts.sync_commercial_catalog import catalog_diff  # noqa: E402


def install(candidate: Path, catalog: Path, *, note: str, now: datetime | None = None,
            expected_sha256: str | None = None, history_dir: Path | None = None) -> str:
    if not note.strip():
        raise ValueError("a non-empty change note is required")
    raw = candidate.read_bytes()
    new_data = validate_catalog(json.loads(raw.decode("utf-8")))
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError("candidate SHA-256 differs from reviewed bytes")
    if "SYNTHETIC_TEST_FIXTURE" in str(new_data.get("purpose", "")):
        raise ValueError("synthetic test catalogs cannot be published")
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    history = history_dir or catalog.parent / "commercial_catalog_history"
    history.mkdir(parents=True, exist_ok=True)
    # Exclusive publication lock prevents two installers backing up/replacing the
    # same prior revision. Never delete another process's lock or fixed temp file.
    lock = catalog.with_name(catalog.name + ".publish.lock")
    lock_fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temporary = None
    try:
        prior = catalog.read_bytes()
        previous = validate_catalog(json.loads(prior.decode("utf-8")))
        prior_hash = hashlib.sha256(prior).hexdigest()
        snapshot = history / f"{stamp.replace(':', '-')}_{prior_hash[:12]}.json"
        if not snapshot.exists():
            with snapshot.open("xb") as stream:
                stream.write(prior)
                stream.flush()
                os.fsync(stream.fileno())
        entry = {"at": stamp, "previous_sha256": prior_hash, "new_sha256": digest,
                 "candidate": candidate.name, "note": note.strip(),
                 "offers": len(new_data["offers"]), "observations": len(new_data["observations"]),
                 "diff": catalog_diff(previous, new_data)}

        def append_event(event):
            log_name = "changes.jsonl" if event == "installed" else "publication_journal.jsonl"
            with (history / log_name).open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({**entry, "event": event}, ensure_ascii=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())

        fd, name = tempfile.mkstemp(prefix=catalog.name + ".", suffix=".tmp", dir=catalog.parent)
        temporary = Path(name)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        append_event("prepared")
        # Also detect writes by operators that do not honor our lock.
        if hashlib.sha256(catalog.read_bytes()).hexdigest() != prior_hash:
            append_event("aborted_current_changed")
            raise ValueError("catalog changed while staging publication")
        os.replace(temporary, catalog)
        append_event("installed")
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
        os.close(lock_fd)
        lock.unlink()
    return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True, help="manually reviewed full catalog JSON")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--note", help="human-readable source/review summary (required for publication)")
    parser.add_argument("--expected-sha256", help="publish only the exact candidate bytes that were reviewed")
    parser.add_argument("--history-dir", type=Path, help="optional directory for exact prior snapshots and append-only publication journals")
    parser.add_argument("--dry-run", action="store_true", help="validate and show diff/hash without changing any file")
    args = parser.parse_args()
    if args.dry_run:
        raw = args.candidate.read_bytes()
        data = validate_catalog(json.loads(raw.decode("utf-8")))
        previous = validate_catalog(json.loads(args.catalog.read_text(encoding="utf-8")))
        print(json.dumps({"candidate_sha256": hashlib.sha256(raw).hexdigest(),
                          "diff": catalog_diff(previous, data)}, ensure_ascii=True, indent=2))
    else:
        if not args.note:
            parser.error("--note is required for publication")
        print(json.dumps({"installed_sha256": install(args.candidate, args.catalog, note=args.note,
                          expected_sha256=args.expected_sha256, history_dir=args.history_dir)}, ensure_ascii=True))


if __name__ == "__main__":
    main()
