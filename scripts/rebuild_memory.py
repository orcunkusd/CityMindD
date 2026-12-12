"""Rebuild secondary indexes from a stopped, restored incident store into a new directory."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from citymind.memory.chroma_lifecycle import persistent_client
from citymind.memory.indexer import index_sqlite_incident


def rebuild(source, target, provider=None):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected restored incident database")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid source database")
        target.mkdir(mode=0o700)
        count = 0
        knowledge = []
        if provider is not None:
            from citymind.knowledge.indexer import index_knowledge_base
            from citymind.memory.semantic_indexer import index_semantic_incident
            knowledge = index_knowledge_base(provider, target)
        for (identifier,) in db.execute("SELECT id FROM incidents ORDER BY id"):
            result = index_sqlite_incident(identifier, source, target)
            if result["index_status"] != "indexed":
                raise ValueError("Incomplete numeric index")
            if provider is not None:
                result = index_semantic_incident(identifier, provider, source, target)
                if result["index_status"] != "indexed":
                    raise ValueError("Incomplete semantic index")
            count += 1
        with persistent_client(target) as client:
            if count and client.get_collection("citymind_incidents", embedding_function=None).count() != count:
                raise ValueError("Incident count mismatch")
            if provider is not None:
                semantic = client.get_collection("citymind_semantic", embedding_function=None)
                if semantic.count() != count + len(knowledge):
                    raise ValueError("Semantic count mismatch")
        return {"incidents": count, "knowledge": len(knowledge), "semantic": provider is not None}


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--semantic", action="store_true")
    args = parser.parse_args()
    provider = None
    if args.semantic:
        from citymind.embeddings.onnx_provider import ONNXEmbeddingProvider
        provider = ONNXEmbeddingProvider()
    print(rebuild(args.source, args.target, provider))
