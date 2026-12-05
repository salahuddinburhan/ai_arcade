"""Tests never write model-call rows into the real data/calls folder."""

from tempfile import mkdtemp

from shared import recorder

recorder.CALLS_DIR = mkdtemp(prefix="arcade-calls-")
