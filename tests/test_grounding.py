import pytest

from indicators_agent.grounding import unsupported_figures

EVIDENCE = ['{"value": 41646.35, "date": "2026-12-27", "change_percent": -3.2174}']


@pytest.mark.parametrize(
    "answer",
    [
        "La UF vale $41.646,35 al 27 de diciembre de 2026.",
        "The UF is 41,646.35 pesos as of December 27, 2026.",
        "Son cerca de $41.646 (27-12-2026).",
        "Cayó un 3,2% durante 2026.",
        "1. Bajó 3,22%\n2. Vale 41646.35",
        "Para 1.500 UF, usa el valor de 41.646,35.",
        "No tengo ese dato.",
    ],
)
def test_supported(answer):
    assert unsupported_figures(answer, "¿Cuánto son 1.500 UF?", EVIDENCE) == []


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("La UF vale $41.746,35.", ["41.746,35"]),
        ("Cayó un 3,3%.", ["3,3"]),
        ("Subirá 5% en 2031.", ["5", "2031"]),
        ("Vale 416.463,5.", ["416.463,5"]),
    ],
)
def test_unsupported(answer, expected):
    assert unsupported_figures(answer, "¿Cuánto vale la UF?", EVIDENCE) == expected


def test_nothing_is_supported_without_evidence():
    assert unsupported_figures("El dólar está a $950.", "¿Dólar hoy?", []) == ["950"]
