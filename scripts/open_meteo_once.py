"""One owner-authorized Open-Meteo ingestion or modeled Izmir advisory."""

import argparse
import getpass
import json
import os
import sys
import warnings
from datetime import UTC, datetime
from time import monotonic

if __package__:
    from scripts.workspace import ROOT, private_environment
else:
    from workspace import ROOT, private_environment

from citymind.ingestion.model_rights import private_root, terms
from citymind.ingestion.modeled_store import check_database, save_snapshot
from citymind.ingestion.open_meteo import ModelDataError, fetch_snapshot


def ingest(root, db, city, terms_digest):
    if city != "izmir":
        raise PermissionError("Izmir must be ingested first")
    if os.path.lexists(db):
        check_database(db)
    fd = os.open(root / f"p12-open-meteo-{city}.attempt",
                 os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as marker:
        json.dump({"city": city, "reserved_at": datetime.now(UTC).isoformat(),
                   "request_budget": 1, "terms_review_sha256": terms_digest}, marker)
        marker.flush()
        os.fsync(marker.fileno())
    directory = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    started = monotonic()
    snapshot, raw = fetch_snapshot(city)
    saved = save_snapshot(db, city, raw, datetime.fromisoformat(snapshot["retrieved_at"]))
    print(json.dumps({key: value for key, value in snapshot.items() if key != "rows"} | {
        "inserted": saved, "provider_requests": 1, "terms_review_sha256": terms_digest,
        "latency_ms": round((monotonic() - started) * 1000),
    }, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("izmir", "advisory"))
    parser.add_argument("--owner-approved-once", action="store_true", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty() or os.getenv("CITYMIND_OFFLINE_DEMO") == "1":
        parser.error("Use a private interactive terminal outside Demo")
    os.umask(0o077)
    root = private_root()
    terms_digest = terms(root)
    db = root / "p12-open-meteo.sqlite3"
    if args.scope != "advisory":
        ingest(root, db, args.scope, terms_digest)
        return
    env = private_environment()
    env.update(CITYMIND_MODELED_DB_PATH=str(db), CITYMIND_E5_DIR=str(ROOT / ".local-reports/final/e5"),
               CITYMIND_CURATED_INDEX=str(ROOT / ".local-reports/final/curated"),
               PYTHONPATH=str(ROOT / "src"), CITYMIND_TEXT_RAIL="nemo", CITYMIND_LOCAL_OTEL="1",
               CITYMIND_GROQ_MODELED_ONCE="approved-free-izmir-modeled-once",
               LLM_PROVIDER="groq", LLM_ENABLED="true", LLM_MODEL="openai/gpt-oss-120b",
               LLM_TIMEOUT_SECONDS="15", LLM_MAX_OUTPUT_TOKENS="256",
               CITYMIND_MAX_RUNTIME_SECONDS="30", CITYMIND_MAX_LLM_CALLS="1",
               CITYMIND_MAX_TOTAL_TOKENS="6000", CITYMIND_MAX_RETRIES="0")
    warnings.simplefilter("error", getpass.GetPassWarning)
    env["GROQ_API_KEY"] = getpass.getpass("GROQ_API_KEY (hidden) > ")
    if not env["GROQ_API_KEY"]:
        raise PermissionError("Missing credential")
    os.execve(sys.executable, [sys.executable, "-B", "-m", "citymind.agents.modeled_advisory"], env)


if __name__ == "__main__":
    try:
        main()
    except ModelDataError as error:
        raise SystemExit(str(error) + ". Reconcile the reserved attempt before reauthorization.") from None
    except Exception:
        raise SystemExit("P12 operation blocked or failed. Reconcile any reserved attempt before reauthorization.") from None
