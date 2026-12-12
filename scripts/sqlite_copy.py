"""Copy quiescent SQLite databases to a new private directory and verify integrity."""
import argparse
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3


def copy_set(source, destination):
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Expected ordinary source directory")
    files = sorted(path for path in source.iterdir() if path.name.endswith(".db"))
    if not files or any(path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1 for path in files):
        raise ValueError("Expected ordinary SQLite databases")
    destination.mkdir(mode=0o700)
    for path in files:
        target = destination / path.name
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Source integrity failure")
            target.touch(mode=0o600, exist_ok=False)
            with closing(sqlite3.connect(target)) as replica:
                db.backup(replica)
                if replica.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Copy integrity failure")
                if replica.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Foreign key failure")
        with target.open("rb") as stream:
            print(hashlib.file_digest(stream, "sha256").hexdigest(), target.name)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    copy_set(args.source, args.destination)
