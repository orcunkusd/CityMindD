"""Fixed UTC scenario. No operational client, filesystem, network or credentials."""
from datetime import datetime, timedelta, timezone
from math import sin
from uuid import UUID

from citymind.detection.anomaly import detect_pm25_anomaly

END = datetime(2026, 1, 31, tzinfo=timezone.utc)
CENTRES = {"Izmir": (38.42, 27.14), "Vienna": (48.21, 16.37), "Barcelona": (41.39, 2.17)}
FACTORS = {"PM2.5": 1, "PM10": 1.7, "NO2": 1.3, "O3": 3, "SO2": .3, "CO": 28}


class Scenario:
    synthetic = True

    def __init__(self, city, selected=None):
        self.selected = selected
        self.city = city
        self.offset = list(CENTRES).index(city)

    def series(self, pollutant="PM2.5"):
        lat, lon = CENTRES[self.city]
        return [dict(city=self.city, station=f"{self.city} {site + 1}",
                     latitude=lat + .035 * site, longitude=lon - .04 * site,
                     pollutant=pollutant, unit="µg/m³", source="Synthetic", license="Demo only",
                     measured_at=(END - timedelta(hours=h)).isoformat(),
                     value=round(FACTORS[pollutant] * (13 + self.offset + site * 4 +
                                 6 * sin(h / 4) + (32 if h % 37 == 0 else 0)), 2))
                for h in range(720) for site in range(2)]

    def measurements(self, limit=100):
        return {"measurements": self.series()[::2][:limit]}

    def anomalies(self):
        rows = []
        for sample in self.measurements()["measurements"]:
            result = detect_pm25_anomaly({"value": sample["value"], "period": {
                "datetimeTo": {"utc": sample["measured_at"]}}}, now=END)
            if result["is_anomaly"]:
                rows.append(dict(measurement=sample, analysis=result))
        return dict(count=len(rows), anomalies=rows)

    def incidents(self, limit=20):
        rows = [dict(id=100*self.offset+i, severity=r["analysis"]["severity"],
                     measurement_value=r["measurement"]["value"], decision="manual_review",
                     created_at=r["measurement"]["measured_at"], data_status=r["analysis"]["data_status"],
                     measured_at=r["measurement"]["measured_at"])
                for i, r in enumerate(self.anomalies()["anomalies"][:limit], 1)]
        return dict(count=len(rows), incidents=rows)

    def incident(self, identifier):
        return next(r for r in self.incidents(100)["incidents"] if r["id"] == identifier)

    def investigations(self, limit=20):
        rows = []
        items = self.incidents(100)["incidents"]
        if self.selected:
            items.sort(key=lambda i: (i["measurement_value"], i["measured_at"]) != self.selected)
        for item in items[:min(6, limit)]:
            rows.append(dict(**item, investigation_id=str(UUID(int=item["id"])),
                             recorded_at=item["created_at"], status="insufficient",
                             measurement_origin="synthetic", rounds=1,
                             stop_reason="no_additional_source", attempted_sources=["demo_cache"],
                             remaining_gaps=["independent_measurement"],
                             evidence=[dict(source="Synthetic · repeated observation", kind="same_sensor",
                                            observed_at=item["measured_at"], pm25_value=item["measurement_value"],
                                            evidence_id=f"demo-{item['id']}")]))
            rows[-1]["decision"] = "insufficient_evidence"
        return {"investigations": rows}

    def investigation(self, identifier):
        return next(r for r in self.investigations()["investigations"] if r["investigation_id"] == identifier)

    def summary(self):
        components = {name: dict(operations=n, successful=n-b, failed=0, skipped=0, blocked=b,
                                 success_rate=(n-b)/n, retries=0, timeouts=0)
                      for name, n, b in [("agent", 18, 0), ("workflow", 6, 0), ("tool", 6, 2), ("network", 2, 2)]}
        return dict(environment="synthetic", generated_at=END.isoformat(),
                    operational=dict(components=components, records_processed=32, source="Synthetic scenario"))
