"""Web demo. Run with: streamlit run app.py"""

import asyncio
import json
import logging

import streamlit as st

from indicators_agent.agent import MAX_QUESTION_CHARS, Result, ask, build_graph, mcp_tools
from indicators_agent.models import load_model, model_name

QUESTIONS_PER_SESSION = 15  # protects the free model quota of the public demo
TIMEOUT_SECONDS = 90
EXAMPLES = [
    "¿Cuánto son 18,5 UF en pesos hoy?",
    "How much did the US dollar change in Chile during 2025?",
    "¿Cuánto cambió la TPM desde enero de 2024?",
]


async def answer(question: str) -> Result:
    async with mcp_tools() as tools:
        return await ask(build_graph(load_model(), tools), question)


def show(result: Result) -> None:
    st.markdown(result.answer.replace("$", r"\$"))
    if not result.verified:
        st.warning("Answer withheld: some figures did not match the source.")
    elif result.evidence:
        st.success("Every figure matches a tool result.")
    with st.expander("How this answer was made"):
        for call in result.tool_calls:
            st.code(f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})", "python")
        for item in result.evidence:
            st.code(item, "json")
        st.caption(
            f"{model_name()} · {result.seconds} s · {result.input_tokens} input and "
            f"{result.output_tokens} output tokens · {result.corrections} corrections"
        )


st.set_page_config(page_title="Chilean indicators agent", page_icon="📈")
st.title("Chilean economic indicators")
st.write(
    "Ask in Spanish or English about the UF, UTM, US dollar, euro, copper, inflation, "
    "Imacec, unemployment or the policy rate. Code checks every figure against the source "
    "before you see it."
)

history = st.session_state.setdefault("history", [])
for past_question, past_result in history:
    st.chat_message("user").write(past_question)
    with st.chat_message("assistant"):
        show(past_result)

if not history:
    for example in EXAMPLES:
        if st.button(example):
            st.session_state.pending = example

typed = st.chat_input("Your question", max_chars=MAX_QUESTION_CHARS)
question = typed or st.session_state.pop("pending", None)
if question and len(history) >= QUESTIONS_PER_SESSION:
    st.info("This demo is limited to 15 questions per visit. Reload the page to start again.")
elif question:
    st.chat_message("user").write(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Checking the source"):
                reply = asyncio.run(asyncio.wait_for(answer(question), TIMEOUT_SECONDS))
        except Exception:
            logging.exception("The agent failed")
            st.error("The agent is not available right now. Please try again in a minute.")
        else:
            history.append((question, reply))
            show(reply)

st.caption("Data: Banco Central de Chile, via findic.cl and mindicador.cl. Not financial advice.")
