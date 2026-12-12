"""Authenticated local reads of modeled evidence."""

import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException

from citymind.ingestion.modeled_store import read_evidence

router = APIRouter()


@router.get("/modeled-air-quality")
def modeled_air_quality(city: Literal["izmir", "barcelona", "vienna"]):
    try:
        return {"evidence": read_evidence(city)}
    except (OSError, sqlite3.Error, ValueError):
        raise HTTPException(503, "Modeled evidence unavailable") from None
