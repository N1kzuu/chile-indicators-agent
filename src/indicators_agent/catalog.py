"""What each indicator means.

The API returns bare numbers. How a number may be used depends on its kind: a
currency can be converted, a rate changes in percentage points, and monthly
inflation has to be compounded. Keeping that here means the model never decides it.
"""

from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    PRICE = "price"  # change is expressed in percent
    RATE = "rate"  # change is expressed in percentage points
    MONTHLY_INFLATION = "monthly_inflation"  # change is compounded


@dataclass(frozen=True)
class Indicator:
    code: str
    name: str
    unit: str
    kind: Kind
    first_year: int
    max_age_days: int  # an older latest value is reported as stale
    convertible: bool = False


# Daily series tolerate long weekends. Monthly ones are published with a lag, and
# are dated on the first day of the month they describe.
_DAILY, _MONTHLY = 10, 100

INDICATORS = {
    i.code: i
    for i in (
        Indicator("uf", "Unidad de Fomento (UF)", "CLP", Kind.PRICE, 1977, _DAILY, True),
        Indicator("utm", "Unidad Tributaria Mensual (UTM)", "CLP", Kind.PRICE, 1990, 40, True),
        Indicator("dolar", "US dollar, observed rate", "CLP", Kind.PRICE, 1982, _DAILY, True),
        Indicator("euro", "Euro", "CLP", Kind.PRICE, 1999, _DAILY, True),
        Indicator("libra_cobre", "Copper, per pound", "USD", Kind.PRICE, 2012, _DAILY),
        Indicator("tpm", "Monetary policy rate (TPM)", "%", Kind.RATE, 1998, _DAILY),
        Indicator("tasa_desempleo", "Unemployment rate", "%", Kind.RATE, 2010, _MONTHLY),
        Indicator("imacec", "Imacec, 12-month change", "%", Kind.RATE, 1997, _MONTHLY),
        Indicator("ipc", "CPI, monthly change (IPC)", "%", Kind.MONTHLY_INFLATION, 1928, _MONTHLY),
    )
}


def get(code: str) -> Indicator:
    try:
        return INDICATORS[code.strip().lower()]
    except KeyError:
        raise ValueError(
            f"Unknown indicator '{code}'. Available: {', '.join(INDICATORS)}."
        ) from None
