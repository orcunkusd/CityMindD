"""Offline, explicitly mocked retrospective scientific report workflow."""

from __future__ import annotations

import json
import math
import re

from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from citymind.scientific.izmir_report import LIMITATIONS, POLLUTANTS


class State(TypedDict, total=False):
    analysis: dict
    response: dict
    advisory: dict


def _projection(analysis: dict) -> dict:
    validation = analysis.get("validation")
    if (
        analysis.get("archive_status") != "archived"
        or analysis.get("freshness") != "stale"
        or analysis.get("data_classification") != "CAMS modeled concentrations"
        or type(validation) is not dict
        or validation.get("status") != "PASS"
        or type(validation.get("source_sha256")) is not str
        or not re.fullmatch("[a-f0-9]{64}", validation["source_sha256"])
        or analysis.get("limitations") != list(LIMITATIONS)
    ):
        raise ValueError("Retrospective workflow requires validated stale modeled evidence")

    fields = ("sample_count", "mean", "median", "p95_type7")
    stats = {
        key: {field: analysis["statistics"][key][field] for field in fields}
        for key in POLLUTANTS
    }
    for values in stats.values():
        count = values["sample_count"]
        if type(count) is not int or count <= 0 or count != stats["pm2_5"]["sample_count"]:
            raise ValueError("Invalid sample count")
        for field in fields[1:]:
            value = values[field]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid concentration")
    corr = analysis["pollutant_correlation"]["value"]
    if corr is not None and (type(corr) not in (int, float) or not -1 <= corr <= 1):
        raise ValueError("Invalid correlation")
    evidence = {
        "statistics": stats,
        "pollutant_correlation": {"value": corr},
        "validation": {"source_sha256": validation["source_sha256"]},
        "limitations": list(LIMITATIONS),
    }
    if len(json.dumps(evidence).encode()) > 1024:
        raise ValueError("Oversized mock evidence")
    return evidence


def demo_response(analysis: dict) -> dict:
    stats = analysis["statistics"]
    corr = analysis["pollutant_correlation"]["value"]
    return {
        "executive_summary": f"Retrospective modeled archive covers {stats['pm2_5']['sample_count']} completed hours; it is a stale archive for retrospective review.",
        "trend_interpretation": (
            f"The paired modeled series have Pearson correlation {corr:.4f}. "
            "Co-variation does not establish a source or mechanism."
            if corr is not None
            else "Pearson correlation is undefined for the paired modeled series."
        ),
        "statistical_findings": {
            pollutant: (
                f"Mean {values['mean']:.4f} µg/m³, median {values['median']:.4f} µg/m³, "
                f"and ninety-fifth percentile {values['p95_type7']:.4f} µg/m³."
            )
            for pollutant, values in stats.items()
        },
        "anomaly_interpretation": "MAD screens are statistical review prompts and do not verify pollution events.",
        "evidence_references": [f"sha256:{analysis['validation']['source_sha256']}", "validation:PASS", "classification:archived-stale-modeled"],
        "uncertainty_and_limitations": analysis["limitations"],
        "recommended_next_steps": ["Compare with independent station observations for the same period.", "Review model-domain provenance and quantify model uncertainty."],
    }


def _matches(value, expected) -> bool:
    """Only exact template text and JSON types are permitted in offline mode."""
    if type(value) is not type(expected):
        return False
    if isinstance(expected, dict):
        return (value.keys() == expected.keys()
                and all(_matches(value[k], v) for k, v in expected.items()))
    if isinstance(expected, list):
        return len(value) == len(expected) and all(map(_matches, value, expected))
    return value == expected


def _validate(analysis: dict, response: dict) -> dict:
    expected = demo_response(_projection(analysis))
    if not _matches(response, expected):
        raise ValueError("Unsupported numerical claim or ungrounded mocked response")
    return _mock_advisory(expected)


def _mock_advisory(expected: dict) -> dict:
    return {
        **expected,
        "disclosure": "OFFLINE MOCKED DEMONSTRATION — NOT LIVE LLM OUTPUT",
        "classification": "archived, stale, modeled",
        "advisory_status": "mocked_offline",
    }


def validate_mock_advisory(analysis: dict, advisory: dict) -> dict:
    expected = _mock_advisory(demo_response(_projection(analysis)))
    if not _matches(advisory, expected):
        raise ValueError("Invalid offline advisory")
    return expected


def run(analysis: dict, response_factory: Callable[[dict], dict] = demo_response) -> dict:
    """Run a local mock response through a small LangGraph state workflow."""
    graph = StateGraph(State)
    graph.add_node("validated_analysis", lambda state: {"analysis": state["analysis"]})
    graph.add_node("mocked_response", lambda state: {"response": response_factory(_projection(state["analysis"]))})
    graph.add_node("evidence_grounding", lambda state: {"advisory": _validate(state["analysis"], state["response"])})
    graph.add_edge(START, "validated_analysis")
    graph.add_edge("validated_analysis", "mocked_response")
    graph.add_edge("mocked_response", "evidence_grounding")
    graph.add_edge("evidence_grounding", END)
    return graph.compile().invoke({"analysis": analysis})["advisory"]
