"""Own the lifetime of embedded Chroma clients used by CityMind."""

from contextlib import contextmanager
from pathlib import Path
from threading import RLock
import weakref
import sqlite3
import os
from contextlib import closing

from citymind.bounded_json import decode

import chromadb


# Chroma creates and tears down per-path systems around a shared refcount.
# Serialize those transitions while allowing independent operations to run.
_client_lock = RLock()


def explicit_embedding_configuration(collection, distance):
    """Check Chroma 1.5.9's serialized fields before Python deserializes them."""
    configuration = collection.configuration_json
    if not isinstance(configuration, dict):
        raise ValueError("Invalid serialized collection configuration")
    hnsw = configuration.get("hnsw")
    if not isinstance(hnsw, dict) or hnsw.get("space") != distance:
        raise ValueError("Incompatible collection distance metric")

    if ("embedding_function" not in configuration
            or configuration["embedding_function"] not in (None, {"type": "legacy"})):
        raise ValueError("Unexpected automatic embedding function")

    # Chroma reads this model field through Collection.schema on writes.
    schema = collection._model.serialized_schema
    if schema is not None and not isinstance(schema, dict):
        raise ValueError("Invalid serialized collection schema")
    # Future fields and list elements must not bypass the raw-field check.
    # Bound traversal even for an aliased or cyclic in-memory model.
    pending = [((), schema), ((), configuration)]
    remaining = 4096
    while pending:
        path, node = pending.pop()
        if not isinstance(node, (dict, list)):
            continue
        remaining -= len(node)
        if remaining < 0 or len(path) > 32:
            raise ValueError("Oversized serialized collection settings")
        entries = node.items() if isinstance(node, dict) else enumerate(node)
        for key, value in entries:
            if key != "embedding_function":
                if isinstance(value, (dict, list)):
                    pending.append(((*path, key), value))
                continue
            if node is configuration:
                continue  # Validated separately above, including the null sentinel.
            inactive = value == {"type": "legacy"} or (
                path[-2:] == ("sparse_vector_index", "config")
                and value == {"type": "unknown"}
            )
            if not inactive:
                raise ValueError("Unexpected automatic embedding function in collection settings")


def _check_settings(node):
    if isinstance(node, list):
        for value in node:
            _check_settings(value)
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "trust_remote_code" and value is not False:
                raise ValueError("Unsafe model settings")
            if key == "embedding_function" and value not in (None, {"type": "legacy"}, {"type": "unknown"}):
                raise ValueError("Unsafe embedding constructor")
            _check_settings(value)


def _trusted_directory(path):
    directory = Path(path).absolute()
    if directory.resolve() != directory:
        raise ValueError("Invalid index path")
    db = directory / "chroma.sqlite3"
    for entry in (directory, db, Path(str(db) + "-wal"), Path(str(db) + "-shm"), Path(str(db) + "-journal")):
        if entry.is_symlink():
            raise ValueError("Linked index path")
        if entry.exists():
            info = entry.stat()
            if info.st_uid != os.getuid() or (entry != directory and
                    (not entry.is_file() or info.st_nlink != 1)):
                raise ValueError("Untrusted index")
    if not db.exists():
        return directory
    # Inspect the pinned embedded schema without invoking Chroma constructors.
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(collections)")}
        if "config_json_str" not in columns:
            raise ValueError("Unrecognized index. Rebuild from SQLite")
        query = ("SELECT config_json_str, schema_str FROM collections LIMIT 65"
                 if "schema_str" in columns else "SELECT config_json_str FROM collections LIMIT 65")
        for index, row in enumerate(conn.execute(query)):
            if index >= 64:
                raise ValueError("Index collection limit exceeded")
            for raw in row:
                if raw is not None:
                    if type(raw) is not str:
                        raise ValueError("Invalid collection settings")
                    settings = decode(raw.encode(), limit=262144, depth=32)
                    if not isinstance(settings, dict):
                        raise ValueError("Invalid collection settings")
                    _check_settings(settings)
    return directory


def _open_client(path):
    with _client_lock:
        return chromadb.PersistentClient(
            path=str(_trusted_directory(path)),
            settings=chromadb.config.Settings(
                chroma_api_impl="chromadb.api.rust.RustBindingsAPI",
                anonymized_telemetry=False,
                allow_reset=False,
            ),
        )


def _close_client(client):
    with _client_lock:
        client.close()


@contextmanager
def persistent_client(path):
    client = _open_client(path)
    try:
        yield client
    finally:
        _close_client(client)


def owned_collection(path, open_collection):
    """Keep the existing return-a-collection API and attach its client's lifetime."""
    client = _open_client(path)
    try:
        collection = open_collection(client)
        weakref.finalize(collection, _close_client, client)
        return collection
    except BaseException:
        _close_client(client)
        raise
