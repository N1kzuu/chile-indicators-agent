# Chilean economic indicators agent

**[Try the live demo](https://chile-indicators-agent.streamlit.app)** in Spanish or English. If it is
asleep, wake it up and give it a minute.

An AI agent that answers questions such as "My rent is 18.5 UF, how much is that in pesos?" and
**never shows a figure that its data source did not return**.

In Chile, rents, mortgages, taxes and salaries are set in units like the UF and the UTM, whose value
in pesos keeps changing. A language model will happily answer these questions from memory, with a
number that looks right and is wrong. This project makes that failure visible and blocks it.

## How it works

```mermaid
flowchart LR
    Q[Question] --> M[Model]
    M -->|tool call| T[MCP server]
    T -->|result| M
    T <--> S[(findic.cl, then<br/>mindicador.cl)]
    M -->|draft answer| V{Every figure<br/>in a tool result?}
    V -->|yes| A[Answer]
    V -->|no, first time| M
    V -->|no, again| W[Answer withheld]
```

- **The model chooses, code calculates.** Four MCP tools look up values, compare dates and convert
  amounts. The model never does arithmetic.
- **A check before every answer.** A LangGraph node extracts the figures from the draft, in Chilean
  or English number format, and looks for each one in the tool results. An unsupported figure goes
  back to the model once. If it happens again, the answer is withheld.
- **Rules live in code.** Prices change in percent, rates in percentage points, and monthly inflation
  is compounded. Old data carries a warning, so it is not presented as current.
- **It survives a source outage.** If findic.cl fails, the client tries mindicador.cl, then the last
  copy saved on disk. Each value keeps its original date and source.

## Run it

You need Python 3.11 or later and a [free Gemini API key](https://aistudio.google.com/apikey).

```bash
pip install -e ".[app,gemini]"
export GOOGLE_API_KEY=your-key
streamlit run app.py
```

In Windows PowerShell, set the key with `$env:GOOGLE_API_KEY = "your-key"`.

From the terminal, with the tool calls, time and tokens:

```bash
indicators-agent "¿Cuánto son 18,5 UF en pesos hoy?" --trace
```

To use another provider, install its extra (`anthropic` or `ollama`) and set the model:

```bash
export INDICATORS_MODEL=anthropic:claude-haiku-5-5
```

### Use the tools from another MCP client

The server works on its own, without a model key. For example, in Claude Desktop:

```json
{ "mcpServers": { "chile-indicators": { "command": "/path/to/your/venv/bin/indicators-mcp" } } }
```

| Tool | What it does |
|---|---|
| `list_indicators` | Lists codes, units and first year |
| `get_indicator` | Value on a date, or the latest one |
| `get_change` | Change between two dates, in the right unit for each indicator |
| `convert` | Converts between CLP, UF, UTM, US dollars and euros |

## Tests and evaluation

```bash
pip install -e ".[dev]"
pytest            # no key or network needed: scripted model, real MCP server and graph
indicators-eval   # 15 cases against a real model, needs a key
```

The [evaluation cases](evals/cases.toml) cover lookups, holidays, conversions, rate changes and
accumulated inflation, plus a false premise, a prompt injection, a forecast request and off-topic
questions. The right figures are calculated when the evaluation runs, because they change daily.

Results on 28 December 2026, with live data and the free Gemini tier:

| Model | Passed | Corrected by the check | Withheld | Median time | Median tokens |
|---|---|---|---|---|---|
| `google_genai:gemini-3.5-flash-lite` | 15/15 | 0 | 0 | 4.7 s | 1284 |

## Limits

- The check proves that a figure exists in the evidence, not that the sentence around it is true. An
  answer could still attach the right number to the wrong date. The evaluation covers that risk.
- A figure in the question counts as known, so the user's own amount can be repeated.
- Accumulated inflation is compounded from monthly figures rounded to one decimal, so it can differ
  slightly from the official one.
- Each question is independent. The agent does not remember the previous one.
- Data comes from [findic.cl](https://findic.cl) and [mindicador.cl](https://mindicador.cl), free
  services that republish Banco Central de Chile figures. They are not official sources, and this is
  not financial advice.
- On the free Gemini tier, Google may use what you send to improve its products.

## License

MIT
