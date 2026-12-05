"""Tests never write model-call rows into the real data/calls folder."""

# Tests always use the free fake model with tracing off, whatever the developer's .env says.
# (load_dotenv never overrides a variable that is already set, so these win.)
import os

os.environ["LLM_PROVIDER"] = "fake"
os.environ["TRACING_ENABLED"] = "false"


from tempfile import mkdtemp

from shared import recorder

recorder.CALLS_DIR = mkdtemp(prefix="arcade-calls-")
