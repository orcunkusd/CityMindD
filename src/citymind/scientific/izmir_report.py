"""Independent validator, analysis and scientific reports for archived Izmir evidence."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import sqlite3
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import fmean, median, pstdev

EXPECTED_SHA256 = "fd2aa94d075fcbb735a746701d8154e7fe63f25b95f5c2b4e851d4e1af4ecf9d"
RIGHTS_SHA256 = "88faf60994bef6e27422596134875becea37f6f92a3053f76bd7692ac5b1f09f"
POLLUTANTS = ("pm2_5", "pm10")
UNITS = {"pm2_5": "μg/m³", "pm10": "μg/m³"}
ATTRIBUTION = ("Open-Meteo air-quality API; Copernicus Atmosphere Monitoring Service (CAMS) "
               "European air-quality ENSEMBLE providers. Individual contributors and selected "
               "auto-domain dataset are unresolved.")
RIGHTS_NOTICE = ("Contains modified Copernicus Atmosphere Monitoring Service Information. "
                 "Open-Meteo attribution and reuse terms, CC BY 4.0, and CAMS licence apply. "
                 "Neither the European Commission nor ECMWF is responsible for use of this information.")


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be timezone-aware UTC")
    return parsed.astimezone(UTC)


def validate_archive(source_path: Path, manifest_path: Path, database_path: Path) -> tuple[dict, list[dict], dict]:
    raw = source_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("source SHA-256 does not match the reviewed digest")
    archive_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if archive_manifest.get("source_sha256") != digest or archive_manifest.get("city") != "izmir":
        raise ValueError("archive manifest identity or digest mismatch")
    if archive_manifest.get("provider") != "open-meteo" or archive_manifest.get("data_classification") != "modeled":
        raise ValueError("manifest provider or modeled classification mismatch")
    retrieved = _utc(archive_manifest["retrieved_at"])
    if archive_manifest.get("units") != UNITS:
        raise ValueError("manifest units mismatch")
    if not archive_manifest.get("attribution") or not archive_manifest.get("rights_notice"):
        raise ValueError("manifest attribution or rights notice missing")
    with sqlite3.connect(database_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        rows = db.execute("SELECT provider, city, digest, retrieved, body, manifest FROM modeled_snapshots").fetchall()
    if integrity != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if len(rows) != 1:
        raise ValueError("expected exactly one SQLite snapshot")
    provider, city, stored_digest, stored_retrieved, body, stored_manifest = rows[0]
    if (provider, city, stored_digest, body) != ("open-meteo", "izmir", digest, raw):
        raise ValueError("SQLite identity or source bytes differ from archive")
    if _utc(stored_retrieved) != retrieved or json.loads(stored_manifest) != archive_manifest:
        raise ValueError("SQLite manifest or retrieval timestamp differs from archive")
    payload = json.loads(raw)
    times = payload["hourly"]["time"]
    arrays = {key: payload["hourly"][key] for key in POLLUTANTS}
    if any(len(values) != 96 for values in (times, *arrays.values())):
        raise ValueError("expected 96 source hours and values per pollutant")
    first = retrieved.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=72)
    parsed_rows = []
    for i, stamp in enumerate(times):
        dt = datetime.strptime(stamp, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
        if dt != first + timedelta(hours=i):
            raise ValueError("source timestamps are not the expected UTC hourly cadence")
        row = {"valid_at": dt.isoformat()}
        for pollutant in POLLUTANTS:
            value = arrays[pollutant][i]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"invalid or missing {pollutant} value")
            row[pollutant] = float(value)
        row["completed"] = dt + timedelta(hours=1) <= retrieved
        parsed_rows.append(row)
    completed = [r for r in parsed_rows if r["completed"]]
    if len(completed) != 94 or len(completed) * 2 != 188:
        raise ValueError("completed-hour coverage differs from reviewed expectation")
    rights_receipt = Path.home() / ".citymind-local/p12-open-meteo-terms.json"
    receipt = json.loads(rights_receipt.read_text(encoding="utf-8"))
    review = Path.home() / ".citymind-local/p12-open-meteo-review.md"
    if hashlib.sha256(review.read_bytes()).hexdigest() != RIGHTS_SHA256 or receipt.get("review_sha256") != RIGHTS_SHA256:
        raise ValueError("reviewed rights receipt digest mismatch")
    validation = {
        "status": "PASS", "source_sha256": digest, "sqlite_integrity": "ok",
        "sqlite_source_byte_parity": True, "manifest_parity": True,
        "source_hours": len(parsed_rows), "completed_hours": len(completed),
        "completed_pollutant_values": len(completed) * 2,
        "incomplete_hours": len(parsed_rows) - len(completed),
        "retrieved_at_utc": retrieved.isoformat(),
        "classification": "CAMS modeled concentrations",
        "freshness_at_validation": "stale", "official_aqi": False,
        "rights_review_sha256": RIGHTS_SHA256,
    }
    return archive_manifest, completed, validation


def _quantile_type7(values: list[float], probability: float) -> float | None:
    """Linear interpolation at h=(n-1)p (Hyndman-Fan type 7, NumPy default)."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    lm, rm = fmean(left), fmean(right)
    ldev, rdev = [x - lm for x in left], [x - rm for x in right]
    denom = math.sqrt(sum(x*x for x in ldev) * sum(y*y for y in rdev))
    return sum(x*y for x, y in zip(ldev, rdev)) / denom if denom else None


LIMITATIONS = (
    "Archived snapshot is stale and does not describe current conditions.",
    "CAMS model estimates are not physical sensor observations.",
    "Model uncertainty and the selected auto-domain dataset are unresolved.",
    "Statistical screening is not a verified pollution incident or causal explanation.",
)


def analyze(manifest: dict, rows: list[dict], validation: dict) -> dict:
    stats = {}
    daily = {}
    for pollutant in POLLUTANTS:
        values = [r[pollutant] for r in rows if r.get(pollutant) is not None]
        if not values:
            stats[pollutant] = {"sample_count": 0, "status": "insufficient_samples"}
            continue
        delta = values[-1] - values[-2] if len(values) >= 2 else None
        previous = values[-2] if len(values) >= 2 else None
        pct = (delta / previous * 100) if delta is not None and previous != 0 else None
        series_daily = {}
        for row in rows:
            value = row.get(pollutant)
            if value is not None:
                day = _utc(row["valid_at"]).date().isoformat()
                series_daily.setdefault(day, []).append(value)
        daily[pollutant] = {day: {"sample_count": len(v), "mean": fmean(v), "minimum": min(v), "maximum": max(v)}
                            for day, v in series_daily.items()}
        latest24 = values[-24:]
        prior23 = values[-24:-1]
        baseline = median(prior23) if len(prior23) == 23 else None
        mad = median([abs(v - baseline) for v in prior23]) if baseline is not None else None
        anomaly = None if mad is None else bool(mad > 0 and abs(values[-1] - baseline) > 6 * mad)
        stats[pollutant] = {
            "sample_count": len(values), "minimum": min(values), "maximum": max(values),
            "mean": fmean(values), "median": median(values), "population_standard_deviation": pstdev(values),
            "p95_type7": _quantile_type7(values, .95), "p95_method": "Hyndman-Fan type 7 linear interpolation",
            "latest_completed_value": values[-1], "hourly_change_absolute": delta,
            "hourly_change_percent": pct, "hourly_change_percent_status": "zero_denominator" if previous == 0 else ("insufficient_samples" if delta is None else "available"),
            "latest_24_hour_mean": fmean(latest24) if len(latest24) == 24 else None,
            "latest_24_hour_sample_count": len(latest24),
            "latest_24_hour_trend": latest24[-1] - latest24[0] if len(latest24) == 24 else None,
            "anomaly_screen": {"method": "absolute deviation from preceding 23-value median > 6 × preceding 23-value MAD",
                               "baseline_median": baseline, "mad": mad, "flag": anomaly,
                               "status": "zero_mad_no_flag" if mad == 0 else ("insufficient_samples" if anomaly is None else "evaluated")},
        }
    left = [r["pm2_5"] for r in rows if r.get("pm2_5") is not None and r.get("pm10") is not None]
    right = [r["pm10"] for r in rows if r.get("pm2_5") is not None and r.get("pm10") is not None]
    correlation = _pearson(left, right)
    return {
        "title": "CITYMIND — Izmir Air Quality Intelligence Report", "city": "Izmir",
        "data_classification": "CAMS modeled concentrations", "current_operational_evidence": False,
        "retrieved_at_utc": manifest["retrieved_at"], "validation": validation,
        "archive_status": "archived", "freshness": "stale",
        "provenance": manifest, "hourly_series_utc": rows,
        "statistics": stats, "daily_aggregates_utc": daily,
        "pollutant_correlation": {"method": "Pearson product-moment correlation",
                                  "sample_count": len(left), "value": correlation,
                                  "status": "zero_variance_or_insufficient_samples" if correlation is None else "available"},
        "units": UNITS, "attribution": manifest.get("attribution", ATTRIBUTION), "rights_notice": manifest.get("rights_notice", RIGHTS_NOTICE),
        "live_ai_advisory": "not executed", "official_aqi": "not calculated",
        "limitations": list(LIMITATIONS),
    }


LABELS = {"pm2_5": "PM2.5", "pm10": "PM10"}


def _daily_table(analysis: dict) -> list[tuple]:
    return [
        (day, LABELS[pollutant], values["sample_count"], f"{values['mean']:.2f}",
         f"{values['minimum']:.2f}", f"{values['maximum']:.2f}")
        for day in sorted(analysis["daily_aggregates_utc"]["pm2_5"])
        for pollutant in POLLUTANTS
        for values in [analysis["daily_aggregates_utc"][pollutant][day]]
    ]


def _screen_table(analysis: dict) -> list[tuple]:
    table = []
    for pollutant in POLLUTANTS:
        stats = analysis["statistics"][pollutant]
        screen = stats["anomaly_screen"]
        baseline = screen["baseline_median"]
        mad = screen["mad"]
        deviation = abs(stats["latest_completed_value"] - baseline)
        table.append((LABELS[pollutant], f"{baseline:.2f}", f"{mad:.2f}",
                      f"{deviation:.2f}", f"{6 * mad:.2f}", "Yes" if screen["flag"] else "No"))
    return table


DAILY_HEADER = ("UTC date", "Pollutant", "Hours", "Mean", "Min", "Max")
SCREEN_HEADER = ("Pollutant", "Baseline median", "MAD", "Abs. deviation", "6 × MAD", "Flag")


def _html_table(header: tuple, rows: list[tuple]) -> str:
    headers = "".join(f'<th scope="col">{html.escape(label)}</th>' for label in header)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table>"


def _chart_coordinates(rows: list[dict], pollutant: str) -> tuple[list[float], int]:
    values = [row[pollutant] for row in rows]
    upper = max(5, math.ceil(max(values) / 5) * 5)
    return values, upper


def _svg_line(rows: list[dict], pollutant: str) -> str:
    values, upper = _chart_coordinates(rows, pollutant)
    left, top, width, height = 55, 20, 800, 190
    points = " ".join(
        f"{left + i * width / (len(values) - 1):.1f},{top + height * (1 - value / upper):.1f}"
        for i, value in enumerate(values)
    )
    grid = []
    for i in range(5):
        y = top + height * (1 - i / 4)
        grid.append(f'<path d="M {left} {y} h {width}" stroke="#d8e2e8"/>'
                    f'<text x="{left - 8}" y="{y + 4}" text-anchor="end">{upper * i / 4:g}</text>')
    for i, row in enumerate(rows):
        if row["valid_at"][11:16] == "00:00":
            x = left + i * width / (len(rows) - 1)
            grid.append(f'<text x="{x}" y="232" text-anchor="middle">{row["valid_at"][5:10]}</text>')
    return (f'<svg viewBox="0 0 900 252" role="img" aria-label="{LABELS[pollutant]} hourly concentration in micrograms per cubic metre">'
            f'{"".join(grid)}<polyline points="{points}" fill="none" stroke="#0f766e" stroke-width="2.5"/>'
            '<text x="855" y="232" text-anchor="end">UTC date</text></svg>')


def generate_html(analysis: dict, rows: list[dict], output: Path) -> None:
    s = analysis["statistics"]
    table_rows = "".join(f"<tr><th>{name}</th><td>{v['sample_count']}</td><td>{v['minimum']:.2f}</td><td>{v['maximum']:.2f}</td><td>{v['mean']:.2f}</td><td>{v['median']:.2f}</td><td>{v['population_standard_deviation']:.2f}</td><td>{v['p95_type7']:.2f}</td><td>{v['latest_completed_value']:.2f}</td></tr>" for name,v in s.items())
    validation = analysis["validation"]
    corr = analysis["pollutant_correlation"]["value"]
    body = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(analysis['title'])}</title><style>
@page{{size:A4;margin:18mm 16mm 18mm;@bottom-right{{content:"CITYMIND · Archived modeled evidence · " counter(page);color:#64748b;font:9pt sans-serif}}}}*{{box-sizing:border-box}}body{{margin:0;color:#163047;font:10.5pt/1.55 Arial,sans-serif}}header{{background:#102a43;color:#fff;padding:56mm 18mm 35mm;min-height:240mm;page-break-after:always;position:relative}}header:after{{content:"SCIENTIFIC REPORT · IZΜIR · ARCHIVED SNAPSHOT";position:absolute;bottom:25mm;left:18mm;color:#8de0d4;letter-spacing:2px;font-size:10pt}}h1{{font-size:34pt;line-height:1.13;max-width:145mm;margin:20mm 0 8mm}}h2{{font-size:19pt;color:#102a43;border-bottom:2px solid #0d9488;padding-bottom:5px;margin:12mm 0 5mm}}h3{{color:#0f766e;margin-bottom:3px}}p{{margin:3mm 0}}.eyebrow{{letter-spacing:2px;text-transform:uppercase;color:#67d5c7}}.banner{{background:#fff4d6;border-left:5px solid #d99000;padding:12px 16px;font-weight:bold}}.metric{{display:inline-block;background:#eff7f7;padding:12px 18px;margin:5px;border-radius:4px}}table{{width:100%;border-collapse:collapse;font-size:9pt;margin:5mm 0}}th,td{{padding:7px;border-bottom:1px solid #d8e2e8;text-align:right}}th:first-child,td:first-child{{text-align:left}}thead{{background:#e8f4f3}}svg{{width:100%;height:auto;margin:2mm 0 6mm}}.note{{color:#526879;font-size:9pt}}.page{{page-break-before:always}}.tag{{display:inline-block;background:#d9f3ef;color:#075e58;padding:3px 8px;border-radius:12px}}</style></head><body>
<header><div class="eyebrow">CityMind · Environmental intelligence</div><h1>CITYMIND — Izmir Air Quality Intelligence Report</h1><p style="font-size:16pt">Independent statistical analysis of archived CAMS modeled estimates</p><p>Retrieved {html.escape(analysis['retrieved_at_utc'])}</p><p class="tag">STALE ARCHIVE · NOT CURRENT CONDITIONS</p></header>
<main><section><h2>Executive summary</h2><p>This report analyzes 94 completed hourly intervals from a 96-hour Open-Meteo snapshot derived from CAMS modeled concentrations. The archive passed byte-parity, manifest, SQLite integrity, UTC cadence, unit and numeric validation. It is stale and must not be used as current operational evidence.</p><div class="banner">Modeled estimates only. No official AQI was calculated. No physical sensor observations, verified pollution incidents, causal findings, or live AI advisory are presented.</div><div class="metric">PM₂.₅ mean <b>{s['pm2_5']['mean']:.2f} μg/m³</b></div><div class="metric">PM₁₀ mean <b>{s['pm10']['mean']:.2f} μg/m³</b></div><div class="metric">Completed hours <b>94</b></div></section>
<section><h2>Data provenance and methodology</h2><p>Location: Izmir, Türkiye (model grid 38.4° N, 27.100002° E). Provider: Open-Meteo air-quality API. Underlying classification: CAMS modeled estimate. Retrieved at {html.escape(analysis['retrieved_at_utc'])}. The source digest and SQLite BLOB were independently compared. Only hours whose end time was at or before original retrieval were selected.</p><p>Descriptive statistics use all completed hourly values. Standard deviation is population standard deviation. P95 uses Hyndman–Fan type 7 linear interpolation at position (n−1)×0.95. Daily aggregates are UTC calendar-day means. Trend is latest minus earliest value among the latest 24 completed hours. Correlation is Pearson product-moment correlation over paired hourly values. The anomaly screen compares the latest value with the preceding 23 values and flags absolute deviation strictly greater than six times their median absolute deviation.</p></section>
<section><h2>Descriptive statistics</h2><table><thead><tr><th>Pollutant</th><th>n</th><th>Min</th><th>Max</th><th>Mean</th><th>Median</th><th>Population SD</th><th>P95</th><th>Latest</th></tr></thead><tbody>{table_rows}</tbody></table><p class="note">All concentrations in μg/m³. Percentage change is undefined when the preceding value is zero. Missing values are excluded from calculations and represented as unavailable.</p></section>
<section class="page"><h2>Hourly concentration series</h2><h3>PM₂.₅ · μg/m³</h3>{_svg_line(rows,'pm2_5')}<h3>PM₁₀ · μg/m³</h3>{_svg_line(rows,'pm10')}<p class="note">Each plotted point is a completed modeled hourly value. Lines connect adjacent archived hours.</p></section>
<section><h2>Daily concentration comparison</h2>{_html_table(DAILY_HEADER, _daily_table(analysis))}<p>Concentrations are in μg/m³. The final UTC day is partial.</p></section>
<section><h2>Pollutant correlation analysis</h2><p>Pearson correlation across {analysis['pollutant_correlation']['sample_count']} aligned completed hours: <b>{f'{corr:.4f}' if corr is not None else 'unavailable due to insufficient samples or zero variance'}</b>.</p><p class="note">Correlation describes co-variation in this modeled series only and does not establish a source, mechanism, or causal relationship.</p></section>
<section><h2>Anomaly screening</h2>{_html_table(SCREEN_HEADER, _screen_table(analysis))}<p>The robust screening rule is a statistical prompt for review. It does not verify a pollution event and is not an alert or health assessment.</p></section>
<section><h2>Environmental interpretation</h2><p>These values represent model-derived particulate concentration estimates for a grid location. They can support retrospective exploration of modeled variation. The archive is stale, and results cannot describe current air quality or local exposure at a particular person’s location.</p></section>
<section><h2>Engineering validation</h2><p>Validation status: PASS. Source SHA-256 matched the reviewed digest. Archived source bytes matched the SQLite snapshot. SQLite integrity check returned “ok”. Source and stored manifests were consistent. Ninety-six UTC source hours were present, of which 94 were complete at retrieval, yielding 188 pollutant values. Rights review digest matched the recorded receipt.</p><p>Source SHA-256 <code>{validation["source_sha256"]}</code>.</p><p>Current operational freshness: stale. Live AI advisory: not executed.</p></section>
<section><h2>Scientific limitations</h2><ul>{''.join(f'<li>{html.escape(x)}</li>' for x in analysis['limitations'])}<li>Hourly model outputs and this short retrospective window are not a regulatory assessment.</li><li>Statistical summaries do not quantify uncertainty or validate model performance.</li></ul></section>
<section><h2>Data licensing and attribution</h2><p>{html.escape(analysis["attribution"])}</p><p>{html.escape(RIGHTS_NOTICE)}</p><p>{html.escape(analysis['rights_notice'])}</p><p class="note">Use remains subject to reviewed noncommercial eligibility, provider terms, attribution obligations and CAMS reuse conditions. Dataset/domain selection and individual contributor identities were not resolved in the archive.</p></section></main></body></html>'''
    output.write_text(body, encoding="utf-8")


def generate_pdf(analysis: dict, rows: list[dict], output: Path, advisory: dict | None = None) -> None:
    if advisory is not None:
        from citymind.agents.scientific_retrospective import validate_mock_advisory

        advisory = validate_mock_advisory(analysis, advisory)

    _render_pdf(analysis, rows, output, advisory)


def _render_pdf(analysis, rows, output, advisory, *, receipt=None):
    """Internal renderer, called only after mode-specific validation."""
    mode = advisory["advisory_status"] if advisory is not None else None
    live = mode == "live_groq"
    simulated = mode == "simulated_adapter"
    if live != (receipt is not None) or (live and receipt.get("mode") != mode):
        raise ValueError("Inconsistent report mode")
    from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

    ink = colors.HexColor("#163047")
    teal = colors.HexColor("#0f766e")
    grid = colors.HexColor("#d8e2e8")
    styles = getSampleStyleSheet()
    styles["Title"].textColor = ink
    styles["Title"].alignment = 0
    styles["Heading1"].textColor = ink
    styles["Heading2"].textColor = teal
    styles["BodyText"].textColor = ink
    styles["BodyText"].leading = 14
    styles["BodyText"].spaceAfter = 8
    doc = SimpleDocTemplate(str(output), pagesize=A4, leftMargin=48, rightMargin=48,
                            topMargin=51, bottomMargin=49, title=analysis["title"], author="CityMind")
    story = []

    def paragraph(value: str, style: str = "BodyText") -> None:
        story.append(Paragraph(html.escape(value), styles[style]))

    def table(header: tuple, values: list[tuple], widths: list[int]) -> None:
        result = Table([header, *values], colWidths=widths, repeatRows=1, hAlign="LEFT")
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#edf5f5")]),
            ("LINEBELOW", (0, -1), (-1, -1), 0.6, grid),
        ]))
        result.spaceAfter = 12
        story.append(result)

    def hourly_chart(pollutant: str) -> None:
        values, upper = _chart_coordinates(rows, pollutant)
        drawing = Drawing(480, 186)
        left, bottom, width, height = 41, 31, 419, 140
        for i in range(5):
            y = bottom + height * i / 4
            drawing.add(Line(left, y, left + width, y, strokeColor=grid))
            drawing.add(String(left - 8, y - 3, f"{upper * i / 4:g}", textAnchor="end",
                               fontSize=8, fillColor=ink))
        points = []
        for i, (row, value) in enumerate(zip(rows, values)):
            x = left + i * width / (len(rows) - 1)
            points.append((x, bottom + value * height / upper))
            if row["valid_at"][11:16] == "00:00":
                drawing.add(Line(x, bottom, x, bottom + height, strokeColor=grid, strokeWidth=.5))
                drawing.add(String(x, 17, row["valid_at"][5:10], textAnchor="middle", fontSize=8, fillColor=ink))
        drawing.add(String(left + width, 17, "UTC date", textAnchor="end", fontSize=8, fillColor=ink))
        drawing.add(PolyLine(points, strokeColor=teal, strokeWidth=1.6))
        story.append(drawing)

    def page_footer(canvas, document) -> None:
        canvas.setStrokeColor(grid)
        canvas.line(48, 41, A4[0] - 48, 41)
        canvas.setFillColor(ink)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(48, 27, "CITYMIND  /  ARCHIVED · STALE · MODELED")
        canvas.drawRightString(A4[0] - 48, 27, str(document.page))
        if simulated:
            canvas.drawRightString(A4[0] - 75, 27, "SIMULATED ADAPTER / NOT GROQ OUTPUT")
        elif live:
            canvas.drawRightString(A4[0] - 75, 27, "LIVE GROQ / HUMAN REVIEW REQUIRED")

    validation = analysis["validation"]
    stats = analysis["statistics"]
    correlation = analysis["pollutant_correlation"]
    paragraph("Izmir Air Quality Intelligence Report", "Title")
    paragraph("Archived, stale CAMS modeled evidence for Izmir, Türkiye", "Heading2")
    paragraph(f"Archive retrieved {analysis['retrieved_at_utc']}. The analysis covers "
              f"{validation['completed_hours']} of {validation['source_hours']} hourly intervals, "
              f"from {rows[0]['valid_at']} through {rows[-1]['valid_at']} (hour start times).")
    paragraph("Descriptive statistics", "Heading1")
    paragraph("Concentrations are in µg/m³. SD is population standard deviation. P95 uses "
              "Hyndman–Fan type 7 linear interpolation.")
    fields = ("minimum", "maximum", "mean", "median", "population_standard_deviation",
              "p95_type7", "latest_completed_value")
    table(("Pollutant", "Hours", "Min", "Max", "Mean", "Median", "SD", "P95", "Latest"),
          [(LABELS[p], stats[p]["sample_count"], *(f"{stats[p][key]:.2f}" for key in fields))
           for p in POLLUTANTS], [82, 44, 49, 49, 49, 49, 49, 49, 60])
    paragraph("Daily aggregates", "Heading1")
    table(DAILY_HEADER, _daily_table(analysis), [100, 76, 64, 80, 80, 80])
    paragraph("UTC calendar-day summaries use completed hours. The last day contains 22 of 24 hours.")
    paragraph("Correlation", "Heading1")
    paragraph(f"Pearson r = {correlation['value']:.4f} across {correlation['sample_count']} paired "
              "hours. This descriptive correlation measures co-variation in the model outputs. "
              "The short time window and serial dependence limit inference about sources and exposure.")

    story.append(PageBreak())
    paragraph("Hourly concentration series", "Heading1")
    paragraph("Hourly intervals are included when their end time was at or before original retrieval. "
              "Lines connect adjacent completed modeled values.")
    for pollutant in POLLUTANTS:
        paragraph(f"{LABELS[pollutant]} (µg/m³)", "Heading2")
        hourly_chart(pollutant)
    paragraph("Median absolute deviation screening", "Heading1")
    paragraph("Each latest value is compared with the median of its preceding 23 values. A flag requires "
              "an absolute deviation strictly greater than six times the median absolute deviation (MAD). "
              "A zero MAD produces no flag under this rule. Concentrations and deviations are in µg/m³.")
    table(SCREEN_HEADER, _screen_table(analysis), [80, 100, 74, 94, 74, 58])

    story.append(PageBreak())
    paragraph("Provenance and validation", "Heading1")
    provenance = analysis["provenance"]
    grid_point = provenance["grid_coordinates"]
    requested = provenance["requested_coordinates"]
    paragraph(f"Open-Meteo air-quality API. Requested coordinates {requested['latitude']}, "
              f"{requested['longitude']}. Returned model grid {grid_point['latitude']}, "
              f"{grid_point['longitude']}. Query used GMT, three past days and one forecast day.")
    paragraph(f"Validation {validation['status']}. SQLite integrity, source-byte parity, manifest parity, "
              "UTC hourly cadence, units, numeric coverage and the rights-review digest were verified. "
              f"The completed intervals yielded {validation['completed_pollutant_values']} values; "
              f"{validation['incomplete_hours']} source intervals were excluded as incomplete.")
    paragraph(f"Source SHA-256 {validation['source_sha256']}")
    paragraph(f"Rights review SHA-256 {validation['rights_review_sha256']}")
    paragraph("Scientific limitations", "Heading1")
    for limitation in analysis["limitations"]:
        paragraph(limitation)
    paragraph("The short retrospective window cannot establish regulatory compliance or characterize "
              "long-term air quality. Initialization and issuance times are unavailable. "
              + ("No official AQI was generated. See the retrospective interpretation for review."
                 if live else "No official AQI or live advisory was generated."))
    paragraph("Attribution and reuse", "Heading1")
    paragraph(analysis["attribution"])
    paragraph(analysis["rights_notice"])
    if advisory:
        story.append(PageBreak())
        paragraph("Retrospective interpretation" if live else
                  "Offline retrospective intelligence demonstration", "Heading1")
        paragraph(advisory["disclosure"], "Heading2")
        sections = (
            ("Executive summary", "executive_summary"),
            ("Environmental trend interpretation", "trend_interpretation"),
            ("PM2.5 and PM10 statistical findings", "statistical_findings"),
            ("Anomaly screening interpretation", "anomaly_interpretation"),
            ("Evidence references", "evidence_references"),
            ("Uncertainty and scientific limitations", "uncertainty_and_limitations"),
            ("Recommended next analytical steps", "recommended_next_steps"),
        )
        for title, key in sections:
            paragraph(title, "Heading2")
            value = advisory[key]
            if key == "statistical_findings":
                for pollutant in POLLUTANTS:
                    paragraph(f"{LABELS[pollutant]}. {value[pollutant]}")
                continue
            values = value if isinstance(value, list) else [value]
            for item in values:
                paragraph(str(item))
        if live:
            for field, value in receipt.items():
                paragraph(f"{field}  {value}")
        elif simulated:
            paragraph("Interpretation categories were supplied by a local test fixture. No provider was called.")
        else:
            paragraph("This section uses a deterministic mocked response for local integration testing.")
    doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)


def _secure_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if stat.S_IMODE(path.stat().st_mode) != 0o700:
        os.chmod(path, 0o700)


def run(source: Path, manifest: Path, database: Path, output_dir: Path) -> dict:
    _secure_dir(output_dir)
    metadata, rows, validation = validate_archive(source, manifest, database)
    analysis = analyze(metadata, rows, validation)
    outputs = {
        "izmir_analysis.json": analysis,
        "izmir_validation.json": validation,
    }
    for filename, payload in outputs.items():
        path = output_dir / filename
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        os.chmod(path, 0o600)
    html_path = output_dir / "izmir_air_quality_report.html"
    generate_html(analysis, rows, html_path)
    os.chmod(html_path, 0o600)
    paths = {"analysis": output_dir / "izmir_analysis.json",
             "validation": output_dir / "izmir_validation.json", "html": html_path}
    pdf_path = output_dir / "izmir_air_quality_report.pdf"
    generate_pdf(analysis, rows, pdf_path)
    os.chmod(pdf_path, 0o600)
    paths["pdf"] = pdf_path
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps({key: str(path) for key,path in run(args.source,args.manifest,args.database,args.output_dir).items()}, indent=2))


if __name__ == "__main__":
    main()
