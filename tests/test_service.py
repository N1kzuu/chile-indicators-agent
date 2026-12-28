import pytest

from indicators_agent.client import DataUnavailable


async def test_latest_value(service):
    result = await service.value("uf")
    assert (result["value"], result["date"]) == (40000, "2026-12-28")
    assert "warning" not in result


async def test_weekend_uses_the_previous_value(service):
    result = await service.value("dolar", "2026-06-07")
    assert (result["value"], result["date"]) == (900, "2026-06-05")


async def test_new_year_uses_the_last_value_of_december(service):
    assert (await service.value("dolar", "2026-01-01"))["date"] == "2025-12-31"


async def test_old_data_is_flagged_as_stale(service):
    assert "Stale" in (await service.value("ipc"))["warning"]


async def test_price_change_is_a_percentage(service):
    result = await service.change("uf", "2026-01-01")
    assert result["change"] == 2000
    assert result["change_percent"] == 5.2632


async def test_rate_change_is_in_percentage_points(service):
    result = await service.change("tpm", "2026-01-02")
    assert result["change_percentage_points"] == -0.5
    assert "change_percent" not in result


async def test_inflation_is_compounded_and_excludes_the_start_month(service):
    result = await service.change("ipc", "2025-10-31", "2025-12-31")
    assert result["accumulated_percent"] == 3.02  # 1.02 * 1.01, without October
    assert "warning" not in result


async def test_missing_inflation_months_are_reported(service):
    result = await service.change("ipc", "2025-10-31", "2026-02-15")
    assert "2 of the 4 months" in result["warning"]


@pytest.mark.parametrize(
    ("amount", "source", "target", "expected"),
    [(100, "uf", "clp", 4_000_000), (100, "uf", "dolar", 4000), (1000, "CLP", "dolar", 1)],
)
async def test_convert(service, amount, source, target, expected):
    assert (await service.convert(amount, source, target))["result"] == expected


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda s: s.value("bitcoin"), "Unknown indicator"),
        (lambda s: s.value("uf", "28-12-2026"), "YYYY-MM-DD"),
        (lambda s: s.value("uf", "2027-01-01"), "future"),
        (lambda s: s.change("uf", "2026-12-28", "2026-01-01"), "before"),
        (lambda s: s.convert(-1, "uf", "clp"), "positive"),
        (lambda s: s.convert(float("nan"), "uf", "clp"), "positive"),
        (lambda s: s.convert(1, "tpm", "clp"), "not a currency"),
    ],
)
async def test_invalid_requests_explain_themselves(service, call, message):
    with pytest.raises(ValueError, match=message):
        await call(service)


async def test_missing_data_is_not_invented(service):
    with pytest.raises(DataUnavailable):
        await service.value("euro", "2020-05-05")
