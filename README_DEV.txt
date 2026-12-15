Install (creates .venv with the package in editable mode):

uv sync

Run unit tests (no network access needed):

uv run python -W error -m unittest

Also run the tests that query live Wikidata services:

MKWIKIDATA_LIVE_TESTS=1 uv run python -W error -m unittest

Publish:

uv run flit build
uv run flit publish
