"""Additional fixed v3 request shapes for the private snapshot worker."""
from dataclasses import dataclass
from datetime import datetime, timedelta, UTC

from citymind.network.errors import URLPolicyViolation

LOCATION = "/v3/locations/2946"
READINGS = "/v3/sensors/2078778/measurements"


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    page: int = 1

    def params(self, path):
        if (type(self.start) is not datetime or type(self.end) is not datetime
                or self.start.tzinfo is not UTC or self.end.tzinfo is not UTC
                or not timedelta(0) < self.end - self.start <= timedelta(days=7)
                or type(self.page) is not int or not 1 <= self.page <= 4):
            raise URLPolicyViolation()
        if path == LOCATION and self.page == 1:
            return dict(limit=1, page=1)
        if path != READINGS:
            raise URLPolicyViolation()
        return dict(datetime_from=self.start.isoformat(), datetime_to=self.end.isoformat(),
                    limit=50, page=self.page)
