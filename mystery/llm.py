"""The language model for Midnight Mansion: a practice model, or Gemini through LangChain.

The model only writes words. Nothing it returns decides the case.
"""

from itertools import cycle
import time

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from shared.arcade import is_fake, llm_settings, setting, thinking
from shared.recorder import record

GAME = "mystery"

# One fixed reply per step, so practice games and tests are free and repeatable.
FAKE_REPLIES = {
    "interrogate": "I was in the conservatory when the clock struck midnight.",
    "search_room": "Dust hangs in the lamplight, and the old floorboards creak underfoot.",
    "consult_files": "The files describe what happened, as quoted in the passages.",
}


class ModelError(RuntimeError):
    """The model failed or timed out. The case must stay as it was."""


_models = {}


def get_llm(step):
    """The chat model for one step. Real models are imported only when LLM_PROVIDER is not fake."""
    if step not in _models:
        if is_fake():
            _models[step] = GenericFakeChatModel(messages=cycle([AIMessage(FAKE_REPLIES[step])]))
        else:
            from langchain_google_genai import ChatGoogleGenerativeAI

            from shared import pace

            pace.install()   # free-tier pacing, only when LLM_MAX_CALLS_PER_MINUTE is set

            settings = llm_settings()
            _models[step] = ChatGoogleGenerativeAI(
                model=settings["LLM_MODEL"],
                google_api_key=settings["LLM_API_KEY"],
                timeout=30,
                max_retries=1,
                **thinking(settings["LLM_MODEL"]),
            )
    return _models[step]


def model_name():
    """Never raises: a missing LLM_MODEL must still leave an error row, not lose it."""
    return "fake" if is_fake() else setting("LLM_MODEL", "unset")


def text_of(message):
    """The reply as plain text. Gemini may return a list of content parts."""
    content = message.content
    if isinstance(content, list):
        content = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    return str(content).strip()


def call_model(step, messages):
    """Call the model for one step, record the call, and return (text, tokens used).

    Any failure is raised as ModelError, so the caller can leave the case unchanged.
    """
    started = time.time()
    try:
        reply = get_llm(step).invoke(messages)
    except Exception as error:
        record(GAME, step, started, 0, 0, model_name(), outcome="error")
        raise ModelError(str(error)) from error
    usage = getattr(reply, "usage_metadata", None) or {}
    tokens_in, tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    record(GAME, step, started, tokens_in, tokens_out, model_name())
    text = text_of(reply)
    if not text:
        raise ModelError("The model returned an empty reply.")
    return text, tokens_in + tokens_out


def reset_models():
    """Forget cached models, so a test can switch provider or patch the fake replies."""
    _models.clear()
