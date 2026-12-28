"""The graph runs with a scripted model and the real MCP server, so no API key is needed."""

import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.memory import create_connected_server_and_client_session

from indicators_agent.agent import FALLBACK, MAX_TOOL_ROUNDS, ask, build_graph
from indicators_agent.server import build_server


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name: str, **args) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"{name}-1"}])


@pytest.fixture
def run(service):
    async def _run(question: str, *script):
        server = build_server(service)._mcp_server
        async with create_connected_server_and_client_session(server) as session:
            tools = await load_mcp_tools(session)
            graph = build_graph(ScriptedModel(messages=iter(script)), tools)
            return await ask(graph, question)

    return _run


async def test_server_exposes_its_tools(service):
    server = build_server(service)._mcp_server
    async with create_connected_server_and_client_session(server) as session:
        names = {tool.name for tool in (await session.list_tools()).tools}
    assert names == {"list_indicators", "get_indicator", "get_change", "convert"}


async def test_answer_backed_by_a_tool_is_shown(run):
    result = await run(
        "¿Cuánto son 100 UF en pesos?",
        call("convert", amount=100, from_unit="uf", to_unit="clp"),
        AIMessage("100 UF son $4.000.000."),
    )
    assert result.answer == "100 UF son $4.000.000."
    assert result.verified and result.corrections == 0
    assert json.loads(result.evidence[0])["result"] == 4_000_000


async def test_every_item_of_a_list_result_is_evidence(run):
    result = await run(
        "¿Desde qué año hay datos?",
        call("list_indicators"),
        AIMessage("La UF desde 1977 y el euro desde 1999."),
    )
    assert result.verified and result.corrections == 0


async def test_invented_figure_is_sent_back_and_corrected(run):
    result = await run(
        "¿A cuánto está el dólar?",
        AIMessage("Está a $850."),
        call("get_indicator", code="dolar"),
        AIMessage("Está a $1.000 al 24 de diciembre de 2026."),
    )
    assert result.verified and result.corrections == 1
    assert "1.000" in result.answer


async def test_answer_is_withheld_if_the_correction_also_fails(run):
    result = await run("¿Dólar?", AIMessage("Está a $850."), AIMessage("Está a $851."))
    assert not result.verified
    assert result.answer == FALLBACK


async def test_tool_errors_reach_the_model_and_are_not_evidence(run):
    result = await run(
        "¿Cuánto valdrá la UF en 2030?",
        call("get_indicator", code="uf", date="2030-01-01"),
        AIMessage("No hago pronósticos."),
    )
    assert result.verified and result.evidence == []


async def test_tool_loop_is_bounded(run):
    loop = [call("get_indicator", code="uf") for _ in range(MAX_TOOL_ROUNDS)]
    result = await run("¿UF?", *loop, AIMessage("La UF vale $40.000."))
    assert len(result.tool_calls) == MAX_TOOL_ROUNDS and result.verified


@pytest.mark.parametrize("question", ["  ", "a" * 1001])
async def test_question_limits(question):
    with pytest.raises(ValueError):
        await ask(None, question)
