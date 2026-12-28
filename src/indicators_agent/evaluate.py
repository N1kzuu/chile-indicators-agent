"""Run the evaluation cases against a real model and print a table for the README.

Expected figures are not written in the cases, because they change every day. Each case
names the calculation that gives the right figure, and it is worked out when the eval runs.
"""

import argparse
import asyncio
import tomllib
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from .agent import Result, ask, build_graph, mcp_tools
from .client import IndicatorClient
from .grounding import contains_figure, has_figures
from .models import load_model, model_name
from .service import IndicatorService

DEFAULT_CASES = Path("evals/cases.toml")


@dataclass
class Score:
    case: str
    failures: list[str]
    result: Result | None = None


def score(case: dict, result: Result, expected: float | None) -> list[str]:
    failures = []
    used = {call["name"] for call in result.tool_calls}
    if not result.verified:
        failures.append("answer was withheld")
    if case.get("tool") and case["tool"] not in used:
        failures.append(f"did not call {case['tool']}")
    if expected is not None and not contains_figure(result.answer, expected):
        failures.append(f"expected {expected}")
    if case.get("no_figures") and has_figures(result.answer):
        failures.append("gave a figure")
    missing = [w for w in case.get("mentions", []) if w.lower() not in result.answer.lower()]
    if missing:
        failures.append(f"does not mention {', '.join(missing)}")
    return failures


async def expected_figure(service: IndicatorService, case: dict) -> float | None:
    if not (spec := case.get("expected")):
        return None
    output = await getattr(service, spec["method"])(*spec["args"])
    return output[spec["field"]]


async def evaluate(cases: list[dict], model: str, pause: float = 0) -> list[Score]:
    client = IndicatorClient()
    service = IndicatorService(client)
    scores = []
    async with mcp_tools() as tools:
        graph = build_graph(load_model(model), tools)
        for position, case in enumerate(cases):
            if position:
                await asyncio.sleep(pause)
            try:
                expected = await expected_figure(service, case)
                result = await ask(graph, case["question"])
                scores.append(Score(case["id"], score(case, result, expected), result))
            except Exception as error:  # one failed request must not lose the whole run
                scores.append(Score(case["id"], [f"{type(error).__name__}: {error}"[:120]]))
            print("PASS" if not scores[-1].failures else "FAIL", case["id"], scores[-1].failures)
    await client.aclose()
    return scores


def table(model: str, scores: list[Score]) -> str:
    done = [s.result for s in scores if s.result]
    passed = sum(not s.failures for s in scores)
    seconds = f"{median(r.seconds for r in done):.1f} s" if done else "n/a"
    tokens = f"{median(r.input_tokens + r.output_tokens for r in done):.0f}" if done else "n/a"
    return (
        "| Model | Passed | Corrected by the check | Withheld | Median time | Median tokens |\n"
        "|---|---|---|---|---|---|\n"
        f"| `{model}` | {passed}/{len(scores)} | {sum(r.corrections > 0 for r in done)} "
        f"| {sum(not r.verified for r in done)} | {seconds} | {tokens} |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the agent with a real model.")
    parser.add_argument("--model", default=model_name(), help="provider:model")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument(
        "--pause", type=float, default=8, help="seconds between cases, for free-tier rate limits"
    )
    args = parser.parse_args()
    cases = tomllib.loads(args.cases.read_text(encoding="utf-8"))["case"]
    scores = asyncio.run(evaluate(cases, args.model, args.pause))
    print("\n" + table(args.model, scores))
    raise SystemExit(any(s.failures for s in scores))


if __name__ == "__main__":
    main()
