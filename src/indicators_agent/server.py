"""MCP server. Works with this agent and with any other MCP client."""

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from . import catalog
from .client import DataUnavailable, MindicadorClient
from .service import IndicatorService


def build_server(service: IndicatorService) -> FastMCP:
    mcp = FastMCP("chile-indicators", log_level="WARNING")

    @mcp.tool()
    async def list_indicators() -> list[dict]:
        """List the available indicators with their codes, units and first year."""
        return [
            {"code": i.code, "name": i.name, "unit": i.unit, "since": i.first_year}
            for i in catalog.INDICATORS.values()
        ]

    @mcp.tool()
    async def get_indicator(code: str, date: str | None = None) -> dict:
        """Get an indicator's value on a date (YYYY-MM-DD), or the latest one without a date.

        If nothing was published that day, returns the previous value and its date.
        """
        return await _safely(service.value(code, date))

    @mcp.tool()
    async def get_change(code: str, start_date: str, end_date: str | None = None) -> dict:
        """Get how much an indicator changed between two dates (YYYY-MM-DD).

        Without end_date, uses today. Prices return a percent change, rates return
        percentage points, and ipc returns the inflation accumulated after the month
        of start_date.
        """
        return await _safely(service.change(code, start_date, end_date))

    @mcp.tool()
    async def convert(amount: float, from_unit: str, to_unit: str, date: str | None = None) -> dict:
        """Convert an amount between clp, uf, utm, dolar and euro, on a date or today."""
        return await _safely(service.convert(amount, from_unit, to_unit, date))

    return mcp


async def _safely(call):
    try:
        return await call
    except (ValueError, DataUnavailable) as error:
        raise ToolError(str(error)) from error


def main() -> None:
    build_server(IndicatorService(MindicadorClient())).run()


if __name__ == "__main__":
    main()
