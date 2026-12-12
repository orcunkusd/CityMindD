"""Read-only MCP server for modeled evidence."""

from typing import Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

from citymind.ingestion.modeled_store import advisory_context, read_evidence

mcp = FastMCP("CityMind modeled air quality")


class ModeledEvidence(BaseModel):
    context: str | None


@mcp.tool()
def modeled_evidence(city: Literal["izmir", "barcelona", "vienna"]) -> ModeledEvidence:
    """Return one completed-hour estimate and provenance from the local model archive."""
    evidence = read_evidence(city)
    return ModeledEvidence(context=advisory_context(evidence) if evidence and evidence["rows"] else None)


if __name__ == "__main__":
    mcp.run(transport="stdio")
