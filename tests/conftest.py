from datetime import date

import httpx
import pytest

from indicators_agent.client import MindicadorClient
from indicators_agent.service import IndicatorService

TODAY = date(2026, 12, 28)

# Invented, round values in the API's format, so expected results are easy to check by hand.
SERIES = {
    "uf": {"2026-12-28": 40000, "2026-12-27": 39990},
    "uf/2026": {"2026-12-28": 40000, "2026-01-01": 38000},
    "dolar": {"2026-12-24": 1000, "2026-12-23": 990},
    "dolar/2026": {"2026-12-24": 1000, "2026-06-05": 900, "2026-01-02": 950},
    "dolar/2025": {"2025-12-31": 940, "2025-12-30": 930},
    "tpm/2026": {"2026-12-24": 4.5, "2026-01-02": 5},
    "tpm": {"2026-12-24": 4.5},
    "ipc": {"2025-12-01": -0.2},
    "ipc/2025": {"2025-12-01": 1, "2025-11-01": 2, "2025-10-01": 5},
}


def respond(request: httpx.Request) -> httpx.Response:
    path = request.url.path.removeprefix("/api/")
    serie = [
        {"fecha": f"{day}T{'04' if '-04-' <= day[4:8] < '-09-' else '03'}:00:00.000Z", "valor": v}
        for day, v in SERIES.get(path, {}).items()
    ]
    return httpx.Response(200, json={"codigo": path.split("/")[0], "serie": serie})


@pytest.fixture
def service(tmp_path) -> IndicatorService:
    http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    return IndicatorService(MindicadorClient(http, tmp_path), today=lambda: TODAY)
