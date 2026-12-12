from contextlib import closing
import json
import sqlite3

import pytest


def test_private_receipts_are_run_bound(tmp_path):
    from scripts.private_check import verify, SCOPE
    for scope, nonce in [(SCOPE, "old"), ("production", "current")]:
        (tmp_path / "private.json").write_text(json.dumps(dict(scope=scope, revision="a", nonce=nonce)))
        with pytest.raises(ValueError, match="stale"):
            verify(tmp_path, "a", "current", 0)


def test_json_boundary():
    from citymind.bounded_json import decode
    for raw in [b'{"v":1,"v":2}', b'1e400', b'NaN', b'['*20+b']'*20, memoryview(b'{}'), b' '*17000]:
        with pytest.raises(ValueError):
            decode(raw)
    assert decode(b'{"v":[42]}') == {"v": [42]}


def test_preopen_settings(tmp_path, monkeypatch):
    from citymind.memory import chroma_lifecycle as store
    monkeypatch.setattr(store.chromadb, "PersistentClient", lambda **kw: pytest.fail("opened index"))
    with closing(sqlite3.connect(tmp_path / "chroma.sqlite3")) as db:
        db.execute("CREATE TABLE collections(config_json_str TEXT, schema_str TEXT)")
        db.execute("INSERT INTO collections VALUES (?, ?)", ("{}", '{"nested":[{"embedding_function":{"type":"known"}}]}'))
        db.commit()
    with pytest.raises(ValueError, match="constructor"):
        with store.persistent_client(tmp_path):
            pytest.fail("entered")


def test_production_entry_refuses_private(tmp_path):
    from pathlib import Path
    import subprocess
    for name in ("build_verified_images", "ci_verified_image_scan"):
        path = Path(__file__).parents[2] / "scripts" / (name + ".sh")
        result = subprocess.run(["/bin/bash", str(path), "--acceptance"], capture_output=True,
                                env={"CITYMIND_PRIVATE_RECEIPT": str(tmp_path / "private.json")})
        assert result.returncode == 2 and b"Private evidence" in result.stderr
