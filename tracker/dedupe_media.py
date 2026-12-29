"""Moves media mirrored before files were named after their content (one copy per ad)
to those shared keys, so each distinct file is stored once.

    python -m tracker.dedupe_media            # only report what could be freed
    python -m tracker.dedupe_media --apply    # copy each file once, point the rows at it
    python -m tracker.dedupe_media --delete   # then delete the old copies nothing uses

Every step can be interrupted and run again. `--apply` deletes nothing, so the old
copies stay until `--delete`, which can't be undone. Both need the worker stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
from pathlib import PurePosixPath
from typing import NamedTuple

import psycopg

from . import db, storage

log = logging.getLogger("dedupe_media")

# Where media was stored before, one object per ad card or Page picture.
OLD_PREFIXES = ("ads/", "pages/")
_KEY_COLUMNS = (
    ("creatives", "media_image_key"), ("creatives", "media_video_key"),
    ("creatives", "media_thumb_key"), ("pages", "profile_picture_key"),
)


class Report(NamedTuple):
    files: int = 0      # old keys in use that were read
    distinct: int = 0   # different files among them
    size: int = 0       # bytes of all of them
    duplicate: int = 0  # bytes of the repeated ones
    missing: int = 0    # keys whose object isn't in storage (left as they are)


def keys_in_use(conn: psycopg.Connection) -> set[str]:
    query = " UNION ".join(f"SELECT {column} AS key FROM {table} WHERE {column} IS NOT NULL"
                           for table, column in _KEY_COLUMNS)
    return {row["key"] for row in conn.execute(query).fetchall()}


def _content(key: str) -> tuple[str, int] | None:
    """SHA-256 and size of an object, read in chunks. None if it isn't in storage."""
    obj = storage.open_object(key)
    if obj is None:
        return None
    digest, size = hashlib.sha256(), 0
    for chunk in obj.chunks(1024 * 1024):
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def dedupe(conn: psycopg.Connection, apply: bool = False) -> Report:
    """Read every file still under an old key. With `apply`, copy each distinct one to
    its shared key and point the rows at it, one file at a time (copy first, so a row
    never names an object that isn't there)."""
    old = sorted(k for k in keys_in_use(conn) if k.startswith(OLD_PREFIXES))
    conn.commit()
    seen: set[str] = set()
    files = size = duplicate = missing = 0
    for i, key in enumerate(old, 1):
        content = _content(key)
        if content is None:
            missing += 1
            continue
        digest, length = content
        new_key = storage.content_key(digest, PurePosixPath(key).suffix)
        files, size = files + 1, size + length
        if new_key in seen:
            duplicate += length
        elif apply and not storage.key_exists(new_key):
            storage.copy_object(key, new_key)
        seen.add(new_key)
        if apply:
            for table, column in _KEY_COLUMNS:
                conn.execute(f"UPDATE {table} SET {column} = %s WHERE {column} = %s", (new_key, key))
            conn.commit()
        if i % 500 == 0:
            log.info("%d of %d files", i, len(old))
    return Report(files, len(seen), size, duplicate, missing)


def delete_unused(conn: psycopg.Connection) -> tuple[int, int]:
    """Delete the objects under the old prefixes that no row refers to. Returns how
    many, and their bytes."""
    used = keys_in_use(conn)
    conn.commit()
    deleted = freed = 0
    for prefix in OLD_PREFIXES:
        for key, size in storage.list_objects(prefix):
            if key not in used:
                storage.delete_object(key)
                deleted, freed = deleted + 1, freed + size
    return deleted, freed


def main(argv: list[str] | None = None) -> int:
    from .worker.scheduler import WorkerLock

    parser = argparse.ArgumentParser(prog="python -m tracker.dedupe_media",
                                     description="Store each mirrored file once.")
    step = parser.add_mutually_exclusive_group()
    step.add_argument("--apply", action="store_true",
                      help="copy each file once and point the rows at it (deletes nothing)")
    step.add_argument("--delete", action="store_true",
                      help="delete the old copies no row uses (can't be undone)")
    args = parser.parse_args(argv)

    lock = WorkerLock()
    # A collection rewrites the rows of the ads it reads, old keys included.
    if (args.apply or args.delete) and not lock.try_take():
        log.error("the worker is running: stop it first")
        return 1
    try:
        with db.connect() as conn:
            if args.delete:
                deleted, freed = delete_unused(conn)
                log.info("%d old copies deleted, %.2f GB freed", deleted, freed / 1e9)
                return 0
            report = dedupe(conn, apply=args.apply)
    finally:
        lock.release()
    log.info("%d files, %.2f GB; %d distinct; %.2f GB are copies; %d missing from storage",
             report.files, report.size / 1e9, report.distinct, report.duplicate / 1e9, report.missing)
    log.info("rows now use the shared files; --delete removes the old copies" if args.apply
             else "nothing was changed; --apply points the rows at one copy of each file")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    raise SystemExit(main())
