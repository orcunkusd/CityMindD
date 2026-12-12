from contextlib import closing
import sqlite3

import pytest

from scripts.sqlite_copy import copy_set


def test_recover_without_overwrite(tmp_path):
    source, backup, restored = (tmp_path / name for name in ("source", "backup", "restored"))
    source.mkdir()
    for name in ("incidents.db", "investigations.db"):
        with closing(sqlite3.connect(source / name)) as db:
            db.execute("CREATE TABLE evidence AS SELECT 42 AS value")
    copy_set(source, backup)
    copy_set(backup, restored)
    with pytest.raises(FileExistsError):
        copy_set(backup, source)
    for name in ("incidents.db", "investigations.db"):
        with closing(sqlite3.connect(restored / name)) as db:
            assert db.execute("SELECT value FROM evidence").fetchall() == [(42,)]


def test_rebuild_secondary_index_from_restored_database(tmp_path):
    from citymind.memory.database import initialize_database, save_incident, get_incident
    from citymind.memory.indexer import index_sqlite_incident
    from citymind.memory.chroma_lifecycle import persistent_client

    original = tmp_path / "source" / "incidents.db"
    initialize_database(original)
    key = save_incident(34.19, "2022-10-25T12:00:00Z", "stale", "high",
                        "historical_analysis_only", original)
    copy_set(original.parent, tmp_path / "backup")
    copy_set(tmp_path / "backup", tmp_path / "recovery")
    recovered = tmp_path / "recovery/incidents.db"
    assert get_incident(key, original) == get_incident(key, recovered)
    vectors = tmp_path / "new-vectors"
    assert index_sqlite_incident(key, recovered, vectors)["index_status"] == "indexed"
    with persistent_client(vectors) as client:
        records = client.get_collection("citymind_incidents", embedding_function=None).get(
            ids=[f"incident-{key}"], include=["metadatas"])
        assert records["metadatas"][0]["incident_id"] == key


@pytest.mark.parametrize("kind", ["directory", "hardlink"])
def test_reject_aliased_databases(tmp_path, monkeypatch, kind):
    from citymind.api.routers.health import readiness
    from citymind.memory.database import initialize_database
    from fastapi import Response

    original = tmp_path / "original"
    original.mkdir()
    target = original / "incidents.db"
    initialize_database(target)
    alias = tmp_path / "alias"
    if kind == "directory":
        alias.symlink_to(original, target_is_directory=True)
    else:
        alias.mkdir()
        (alias / target.name).hardlink_to(target)
    monkeypatch.setenv("CITYMIND_DB_PATH", str(alias / target.name))
    assert readiness(Response()).status == "not_ready"
    with pytest.raises(ValueError):
        copy_set(alias, tmp_path / "backup")
    assert not (tmp_path / "backup").exists()
