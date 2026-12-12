"""Synthetic Graphiti persistence experiment. Uses typed facts without model extraction."""
import asyncio
from datetime import datetime, timedelta, UTC
import json
import os
from pathlib import Path
import resource
import shutil
import tempfile
from time import perf_counter
from uuid import uuid5, NAMESPACE_URL

os.environ.update(GRAPHITI_TELEMETRY_ENABLED="false", DO_NOT_TRACK="1")
from graphiti_core.driver.relate_driver import RelateDriver
from graphiti_core.nodes import EntityNode
from graphiti_core.edges import EntityEdge

GROUP = "synthetic"
OBS = datetime(2026, 1, 1, tzinfo=UTC)
INGEST = OBS + timedelta(minutes=5)
TYPES = ("City", "Station", "Sensor", "Pollutant", "Measurement", "Incident",
         "Investigation", "Evidence", "Advisory", "Review")
LINKS = (
    (0, 1, "contains", "observed"), (1, 2, "hosts", "observed"),
    (2, 4, "reported", "observed"), (4, 3, "measures", "observed"),
    (4, 5, "flagged", "inferred"), (6, 5, "examines", "observed"),
    (6, 7, "references", "observed"), (7, 4, "documents", "observed"),
    (6, 8, "proposes", "hypothesis"), (9, 8, "reviewed", "observed"),
)


def identity(kind):
    return str(uuid5(NAMESPACE_URL, "synthetic:izmir:01:" + kind.casefold().strip()))


async def run(folder):
    assert identity(" Station ") == identity("station")
    begin = perf_counter()
    driver = await RelateDriver.open(folder / "lab")
    await driver.build_indices_and_constraints()
    opened = perf_counter()
    try:
        for kind in TYPES:
            node = EntityNode(uuid=identity(kind), name=kind, labels=["Entity", kind],
                              group_id=GROUP, created_at=INGEST,
                              attributes=dict(source="synthetic:episode:01", observed=OBS.isoformat()))
            await node.save(driver)
        for i,j,name,status in LINKS:
            edge = EntityEdge(uuid=identity(name), group_id=GROUP, name=name, fact=status,
                              source_node_uuid=identity(TYPES[i]), target_node_uuid=identity(TYPES[j]),
                              valid_at=OBS, invalid_at=OBS + timedelta(hours=1),
                              created_at=INGEST, episodes=["synthetic:episode:01"])
            await edge.save(driver)
            await edge.save(driver)
        edges = await EntityEdge.get_by_uuids(driver, [identity(link[2]) for link in LINKS])
        assert len(edges) == len(LINKS)
    finally:
        await driver.close()
    saved = perf_counter()
    backup = folder.parent / "restored"
    shutil.copytree(folder, backup)
    driver = await RelateDriver.open(backup / "lab")
    try:
        for i,j,name,status in LINKS:
            edge = await EntityEdge.get_by_uuid(driver, identity(name))
            assert edge.source_node_uuid == identity(TYPES[i]) and edge.target_node_uuid == identity(TYPES[j])
            assert edge.fact == status and edge.episodes == ["synthetic:episode:01"]
            assert edge.created_at == INGEST and edge.valid_at <= INGEST < edge.invalid_at
            assert not edge.valid_at <= OBS + timedelta(hours=1) < edge.invalid_at
    finally:
        await driver.close()
    print(json.dumps(dict(open_s=opened-begin, save_s=saved-opened, restore_s=perf_counter()-saved,
                          nodes=len(TYPES), edges=len(LINKS), llm_calls=0, tokens=0,
                          bytes=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()),
                          peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "store"
        path.mkdir()
        asyncio.run(run(path))
