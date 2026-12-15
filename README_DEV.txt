Install (creates .venv with the package in editable mode):

uv sync

Run unit tests (no network access needed):

uv run python -W error -m unittest

Also run the tests that query live Wikidata services:

MKWIKIDATA_LIVE_TESTS=1 uv run python -W error -m unittest

Lint and type check (CI runs both):

uv run ruff check .
uv run mypy

Publish:

1. Set __version__ in mkwikidata/__init__.py, commit and push.
2. Build the wheel and source archive into a clean dist/ folder:

rm -rf dist
uv build

3. Upload them to PyPI. uv publish doesn't read ~/.pypirc, so pass a PyPI API
   token in the UV_PUBLISH_TOKEN environment variable (or with --token):

UV_PUBLISH_TOKEN=pypi-... uv publish

4. Tag the release, e.g. git tag -a v0.18 -m "mkwikidata 0.18", and push the tag.
