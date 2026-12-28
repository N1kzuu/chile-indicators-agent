import argparse
import asyncio
import json
import sys

from .agent import ask, build_graph, mcp_tools
from .models import load_model, model_name


async def run(question: str, model: str, trace: bool) -> None:
    async with mcp_tools() as tools:
        result = await ask(build_graph(load_model(model), tools), question)
    print(result.answer)
    if trace:
        for call in result.tool_calls:
            print(f"  tool: {call['name']} {json.dumps(call['args'])}", file=sys.stderr)
        print(
            f"  verified: {result.verified}, corrections: {result.corrections}, "
            f"{result.seconds}s, tokens: {result.input_tokens} in / {result.output_tokens} out",
            file=sys.stderr,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask about Chilean economic indicators.")
    parser.add_argument("question")
    parser.add_argument("--model", default=model_name(), help="provider:model")
    parser.add_argument("--trace", action="store_true", help="show tool calls, time and tokens")
    args = parser.parse_args()
    asyncio.run(run(args.question, args.model, args.trace))


if __name__ == "__main__":
    main()
