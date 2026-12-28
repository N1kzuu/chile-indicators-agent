from datetime import date, datetime

import httpx
import pytest

from indicators_agent.client import DataUnavailable, IndicatorClient, Point, _chile_day, _is_closed

OK = {"serie": [{"fecha": "2026-12-24T03:00:00.000Z", "valor": 1000}]}


def client_for(cache_dir, *responses) -> tuple[IndicatorClient, list]:
    calls, queue = [], list(responses)

    def handler(request):
        calls.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return IndicatorClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)), cache_dir
    ), calls


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def instant(_):
        pass

    monkeypatch.setattr("indicators_agent.client.asyncio.sleep", instant)


def test_days_are_read_in_chilean_time_in_summer_and_winter():
    assert _chile_day("2026-12-24T03:00:00.000Z") == date(2026, 12, 24)
    assert _chile_day("2026-07-01T04:00:00.000Z") == date(2026, 7, 1)
    assert _chile_day("2026-12-24") == date(2026, 12, 24)


async def test_retries_then_caches(tmp_path):
    client, calls = client_for(tmp_path, httpx.ConnectError("down"), httpx.Response(200, json=OK))
    assert (await client.recent("dolar"))[0].value == 1000
    await client.recent("dolar")
    assert [c.url.host for c in calls] == ["findic.cl"] * 2


async def test_second_source_covers_for_the_first(tmp_path):
    client, calls = client_for(tmp_path, *[httpx.Response(503)] * 2, httpx.Response(200, json=OK))
    assert (await client.recent("dolar"))[0].source == "mindicador.cl"
    assert calls[-1].url.host == "mindicador.cl"


async def test_gives_up_with_a_clear_error(tmp_path):
    client, calls = client_for(tmp_path, *[httpx.Response(503)] * 4)
    with pytest.raises(DataUnavailable, match="not responding"):
        await client.recent("dolar")
    assert len(calls) == 4


@pytest.mark.parametrize("body", [{}, {"serie": [{"fecha": "x", "valor": 1}]}, {"serie": None}])
async def test_rejects_unexpected_payloads(tmp_path, body):
    client, _ = client_for(tmp_path, *[httpx.Response(200, json=body)] * 2)
    with pytest.raises(DataUnavailable, match="not responding"):
        await client.recent("dolar")


async def test_uses_the_saved_copy_when_the_source_is_down(tmp_path):
    client, _ = client_for(tmp_path, httpx.Response(200, json=OK))
    await client.recent("dolar")
    restarted, _ = client_for(tmp_path, *[httpx.Response(500)] * 4)
    assert await restarted.recent("dolar") == [Point(date(2026, 12, 24), 1000)]


async def test_past_years_are_requested_once(tmp_path):
    client, calls = client_for(tmp_path, httpx.Response(200, json=OK))
    await client.year("dolar", 2020)
    restarted, more_calls = client_for(tmp_path)
    await restarted.year("dolar", 2020)
    assert (len(calls), len(more_calls)) == (1, 0)


async def test_a_damaged_copy_is_ignored(tmp_path):
    (tmp_path / "dolar.json").write_text("[[1")
    client, _ = client_for(tmp_path, *[httpx.Response(500)] * 4)
    with pytest.raises(DataUnavailable):
        await client.recent("dolar")


@pytest.mark.parametrize(("today", "closed"), [("2027-02-10", False), ("2027-04-01", True)])
def test_a_year_closes_once_december_is_published(monkeypatch, today, closed):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(f"{today}T12:00:00").replace(tzinfo=tz)

    monkeypatch.setattr("indicators_agent.client.datetime", Clock)
    assert _is_closed(2026) is closed
