"""Model choice lives in configuration, so providers can be swapped and compared."""

import os

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"


def model_name() -> str:
    return os.environ.get("INDICATORS_MODEL") or DEFAULT_MODEL


def load_model(name: str | None = None) -> BaseChatModel:
    return init_chat_model(name or model_name())
