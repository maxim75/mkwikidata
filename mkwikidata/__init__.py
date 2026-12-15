"""Utility functions for working with Wikidata"""

import re
from collections.abc import Mapping
from string import Template
from typing import Any

import requests

__version__ = "0.17"

# Wikidata Query Service v2 (QLever backend). Wikidata is moving to these
# endpoints; the v1 endpoints (https://query.wikidata.org/sparql and
# https://query-scholarly.wikidata.org/sparql) stay available until June 2027:
# https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/WDQS_backend_update/Migrate
WIKIDATA_SERVICE_URL = "https://query-next.wikidata.org/sparql"
WIKIDATA_SCHOLARLY_SERVICE_URL = "https://query-scholarly-next.wikidata.org/sparql"
DEFAULT_SERVICE_URL = WIKIDATA_SERVICE_URL

# Wikimedia's User-Agent policy asks clients to identify themselves:
# https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy
DEFAULT_USER_AGENT = (
    f"mkwikidata/{__version__} (https://github.com/maxim75/mkwikidata) "
    f"requests/{requests.__version__}"
)

_POINT_RE = re.compile(r"Point\((-?[\d.]+) (-?[\d.]+)\)", re.IGNORECASE)
_ENTITY_URL_RE = re.compile(r"https?://.*/entity/([A-Z]\d+)")
_SERVER_EXCEPTION_RE = re.compile(r"^[\w.$]+(?:Exception|Error): (.+)$", re.MULTILINE)
_LITERAL_ESCAPES = str.maketrans(
    {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
)


class QueryError(requests.HTTPError):
    """The SPARQL service rejected the query or didn't return JSON results.

    The message includes the service's reason.
    """


def literal(value: str, lang: str | None = None) -> str:
    """Return ``value`` as a quoted, escaped SPARQL string literal.

    Use it for query parameters that are strings: ``literal("London", "en")``
    gives ``"London"@en``.
    """
    result = '"' + str(value).translate(_LITERAL_ESCAPES) + '"'
    if lang:
        result += "@" + lang
    return result


def get_coordinates_from_wd_point(point_str: str) -> tuple[float, float] | None:
    """Return (latitude, longitude) from a WKT string such as "Point(151.02 -34.01)".

    The "Point" keyword is matched in any case, so "POINT(151.02 -34.01)" works too.
    """
    match = _POINT_RE.match(point_str)
    if match is None:
        return None
    lng, lat = match.groups()
    return float(lat), float(lng)


def get_id_from_url(url: str) -> str | None:
    """Return the entity id (e.g. "Q44") from an entity URL."""
    match = _ENTITY_URL_RE.match(url)
    if match is None:
        return None
    return match.group(1)


def get_int_id_from_url(url: str) -> int | None:
    """Return the numeric part of the entity id (e.g. 44 for Q44) from an entity URL."""
    result = get_id_from_url(url)
    if result is None:
        return None
    return int(result[1:])


def run_query(
    query: str,
    params: Mapping[str, Any] | None = None,
    service_url: str | None = None,
    *,
    timeout: float = 60,
    user_agent: str = DEFAULT_USER_AGENT,
) -> dict[str, Any]:
    """Run a SPARQL query and return the parsed JSON response.

    ``$name`` placeholders in the query are replaced with the values in
    ``params`` as raw text, so string values need quotes in the query
    (``"$name"@en``) or :func:`literal` (``params={"name": literal("London", "en")}``).
    Raises :class:`QueryError` (a ``requests.HTTPError``) if the service rejects
    the query or doesn't return JSON (for example, a login page).
    """
    execute_query = Template(query).substitute(params or {})
    response = requests.post(
        service_url or DEFAULT_SERVICE_URL,
        data={"query": execute_query, "format": "json"},
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": user_agent,
        },
        timeout=timeout,
    )
    if not response.ok:
        raise _query_error(response)
    try:
        return response.json()
    except requests.JSONDecodeError:
        content_type = response.headers.get("Content-Type", "unknown content type")
        hint = " after a redirect; the service may require a login" if response.history else ""
        raise QueryError(
            f"Expected JSON results but got {content_type} from {response.url}{hint}",
            response=response,
        ) from None


def _query_error(response: requests.Response) -> QueryError:
    reason = response.text.strip()
    match = _SERVER_EXCEPTION_RE.findall(reason)
    try:
        # QLever (Wikidata Query Service v2) returns a JSON error object.
        error = response.json()
    except requests.JSONDecodeError:
        error = None
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        reason = error["message"]
    elif match:
        # Wikidata returns a Java stack trace; the innermost exception message
        # (e.g. "Lexical error at line 5, column 26") is the useful part.
        reason = match[-1]
    elif len(reason) > 1000:
        reason = reason[:1000] + "..."
    message = f"{response.status_code} {response.reason}: {reason}" if reason else (
        f"{response.status_code} {response.reason}"
    )
    return QueryError(message, response=response)


def convert_response_for_data_frame(
    query_result: Mapping[str, Any],
) -> tuple[list[list[str | None]], list[str]]:
    """Return (rows, columns) from a SPARQL JSON result, ready for pandas.DataFrame."""
    columns: list[str] = query_result["head"]["vars"]
    result = [
        [row[column]["value"] if column in row else None for column in columns]
        for row in query_result["results"]["bindings"]
    ]
    return result, columns


def run_query_for_dataframe(
    query: str,
    params: Mapping[str, Any] | None = None,
    service_url: str | None = None,
    *,
    timeout: float = 60,
    user_agent: str = DEFAULT_USER_AGENT,
) -> tuple[list[list[str | None]], list[str]]:
    """Run a query and return (rows, columns) for pandas.DataFrame."""
    query_result = run_query(
        query,
        params=params,
        service_url=service_url,
        timeout=timeout,
        user_agent=user_agent,
    )
    return convert_response_for_data_frame(query_result)
