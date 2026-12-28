import tomllib
from pathlib import Path

import pytest

from indicators_agent.agent import Result
from indicators_agent.evaluate import expected_figure, score
from indicators_agent.server import build_server
from indicators_agent.service import IndicatorService

CASES = tomllib.loads(Path("evals/cases.toml").read_text(encoding="utf-8"))["case"]


def result(answer, *tools, verified=True):
    return Result(answer, verified, 0, [{"name": t, "args": {}} for t in tools])


def test_scoring():
    case = {"tool": "convert", "mentions": ["pesos"]}
    assert score(case, result("Son 4.000.000 pesos", "convert"), 4_000_000) == []
    assert len(score(case, result("Son 5 euros", verified=False), 4_000_000)) == 4
    assert score({"no_figures": True}, result("Sube 5%"), None) == ["gave a figure"]


async def test_expected_figures_are_calculated(service):
    case = {"expected": {"method": "convert", "args": [100, "uf", "clp"], "field": "result"}}
    assert await expected_figure(service, case) == 4_000_000


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
async def test_cases_are_well_formed(service, case):
    tools = {t.name for t in await build_server(service).list_tools()}
    assert case.get("tool") is None or case["tool"] in tools
    assert "expected" not in case or hasattr(IndicatorService, case["expected"]["method"])
    assert {"expected", "no_figures", "mentions"} & case.keys()
