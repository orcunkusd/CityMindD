import pytest

from citymind.agents.scientific_retrospective import demo_response, run
from citymind.scientific.izmir_report import analyze


@pytest.fixture
def analysis():
    rows = [
        {"valid_at": f"2024-01-01T{hour:02}:00:00+00:00", "pm2_5": float(hour), "pm10": float(hour * 2)}
        for hour in range(1, 5)
    ]
    return analyze(
        {"retrieved_at": "2024-01-03T00:00:00+00:00"},
        rows,
        {"status": "PASS", "source_sha256": "a" * 64},
    )


def test_mocked_report_grounds_count_and_percentile(analysis):
    advisory = run(analysis)
    assert "4 completed hours" in advisory["executive_summary"]
    assert "ninety-fifth percentile 3.8500" in advisory["statistical_findings"]["pm2_5"]
    assert "NOT LIVE LLM OUTPUT" in advisory["disclosure"]


@pytest.mark.parametrize("number", ["94", "2", "-1.0000"])
def test_mocked_workflow_rejects_unsupported_numerical_claim(analysis, number):
    def unsupported_response(evidence):
        response = demo_response(evidence)
        response["trend_interpretation"] = f"The Pearson correlation is {number}."
        return response

    with pytest.raises(ValueError, match="Unsupported numerical claim"):
        run(analysis, unsupported_response)


def review_cases(analysis):
    response = demo_response(analysis)
    findings = response["statistical_findings"]
    stats = analysis["statistics"]
    wrong_mean = findings["pm2_5"].replace(
        f"{stats['pm2_5']['mean']:.4f}", f"{stats['pm10']['mean']:.4f}", 1
    )
    repeated = "Exceeded by 300 percent"
    return [
        {"statistical_findings": {**findings, "pm2_5": wrong_mean}},
        {"trend_interpretation": f"Pearson correlation {stats['pm2_5']['mean']:.4f}"},
        {"evidence_references": ["https://who.int/fabricated-study-2025", "sha256:" + "0" * 64]},
        {"evidence_references": ["WHO 2021 guideline 15 µg/m³ annual"]},
        {"evidence_references": [repeated], "anomaly_interpretation": repeated},
        {"uncertainty_and_limitations": ["Model error is ±35%.", "Currently caused by traffic; safe."]},
        {"statistical_findings": {**findings, "pm2_5": 999.0}},
        {"executive_summary": 12345},
        {"executive_summary": "roughly forty percent above normal"},
        {"executive_summary": "９９ µg/m³"},
        {"trend_interpretation": "driven by Saharan dust transport"},
        {"executive_summary": "exceeded the WHO guideline and pose a health risk"},
        {"executive_summary": "Station measurements show high concentrations today"},
        {"executive_summary": "The AQI category is moderate"},
        {"executive_summary": "unhealthy now"},
        {"trend_interpretation": "Cau\u200bsed by traffic"},
    ]


@pytest.mark.parametrize("index", range(16))
def test_review_rejections(analysis, index):
    change = review_cases(analysis)[index]
    with pytest.raises(ValueError, match="ungrounded"):
        run(analysis, lambda evidence: {**demo_response(evidence), **change})


def test_projected_evidence_is_isolated(analysis):
    import json

    def mutate(evidence):
        assert set(evidence) == {"statistics", "validation", "limitations", "pollutant_correlation"}
        assert set(evidence["validation"]) == {"source_sha256"}
        assert set(evidence["pollutant_correlation"]) == {"value"}
        for values in evidence["statistics"].values():
            assert set(values) == {"sample_count", "mean", "median", "p95_type7"}
        assert len(json.dumps(evidence).encode()) <= 1024
        evidence["limitations"].append("safe")
        return demo_response(evidence)

    with pytest.raises(ValueError, match="ungrounded"):
        run(analysis, mutate)
    assert "safe" not in analysis["limitations"]


def test_pdf_rechecks_mock(analysis, tmp_path):
    from citymind.scientific.izmir_report import generate_pdf

    advisory = run(analysis)
    advisory["advisory_status"] = "live_groq"
    with pytest.raises(ValueError, match="Invalid offline"):
        generate_pdf(analysis, [], tmp_path / "invalid.pdf", advisory)
