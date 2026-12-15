Install (creates .venv with the package in editable mode):

uv sync

Run unit tests:

uv run python -m unittest

Publish:

uv run flit build
uv run flit publish
