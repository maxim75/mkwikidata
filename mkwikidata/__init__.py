"""Utility functions for working with Wikidata"""

import re
from collections.abc import Mapping
from importlib.metadata import version
from string import Template
from typing import Any

import requests

__version__ = "0.19"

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
    f"requests/{version('requests')}"
)

_NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
# A WKT point, optionally prefixed by the IRI of a globe other than Earth,
# e.g. "<http://www.wikidata.org/entity/Q405> Point(-75.04 -86.3)" on the Moon.
_POINT_RE = re.compile(
    rf"(?:<[^<>\s]+>\s+)?Point\(\s*({_NUMBER})\s+({_NUMBER})\s*\)", re.IGNORECASE
)
# An entity id, optionally with a lexeme form or sense suffix: Q44, P31, L7-F4.
_ENTITY_URL_RE = re.compile(r"https?://\S*/entity/([A-Z]\d+(?:-[A-Z]\d+)?)")
_LANGUAGE_TAG_RE = re.compile(r"[a-zA-Z]+(?:-[a-zA-Z0-9]+)*")
_SERVER_EXCEPTION_RE = re.compile(r"^[\w.$]+(?:Exception|Error): (.+)$", re.MULTILINE)
_LITERAL_ESCAPES = str.maketrans(
    {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
)


class QueryError(requests.HTTPError):
    """The SPARQL service rejected the query or didn't return JSON results.

    The message includes the service's reason.
    """


def literal(value: object, lang: str | None = None) -> str:
    """Return ``value``, converted with ``str()``, as a quoted, escaped SPARQL string literal.

    Use it for query parameters that are strings: ``literal("London", "en")``
    gives ``"London"@en``. Raises ``ValueError`` if ``lang`` isn't a valid
    language tag.
    """
    result = '"' + str(value).translate(_LITERAL_ESCAPES) + '"'
    if lang:
        if not _LANGUAGE_TAG_RE.fullmatch(lang):
            raise ValueError(f"Invalid language tag: {lang!r}")
        result += "@" + lang
    return result


def get_coordinates_from_wd_point(point_str: str) -> tuple[float, float] | None:
    """Return (latitude, longitude) from a WKT string such as "Point(151.02 -34.01)".

    The "Point" keyword is matched in any case, so "POINT(151.02 -34.01)" works too.
    For coordinates on another globe, such as
    "<http://www.wikidata.org/entity/Q405> Point(-75.04 -86.3)" on the Moon, the
    globe is ignored and the coordinates on that globe are returned.
    Returns ``None`` if the string isn't a WKT point.
    """
    match = _POINT_RE.fullmatch(point_str.strip())
    if match is None:
        return None
    lng, lat = match.groups()
    return float(lat), float(lng)


def get_id_from_url(url: str) -> str | None:
    """Return the entity id (e.g. "Q44" or "L7-F4") from an entity URL."""
    match = _ENTITY_URL_RE.fullmatch(url)
    if match is None:
        return None
    return match.group(1)


def get_int_id_from_url(url: str) -> int | None:
    """Return the numeric part of the entity id (e.g. 44 for Q44) from an entity URL.

    Returns ``None`` for ids that aren't a single number, such as the lexeme
    form "L7-F4".
    """
    result = get_id_from_url(url)
    if result is None or "-" in result:
        return None
    return int(result[1:])


def run_query(
    query: str,
    params: Mapping[str, Any] | None = None,
    service_url: str | None = None,
    *,
    timeout: float = 60,
    user_agent: str | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Run a SPARQL query and return the parsed JSON response.

    If ``params`` is given, ``$name`` placeholders in the query are replaced
    with its values as raw text, so string values need quotes in the query
    (``"$name"@en``) or :func:`literal` (``params={"name": literal("London", "en")}``).
    A literal ``$`` must then be written as ``$$``. Without ``params`` the query
    is sent unchanged.

    Pass a ``requests.Session`` as ``session`` to reuse connections across
    queries, or to add retries, cookies, authentication or proxies; the caller
    keeps ownership of it. The ``User-Agent`` header is ``user_agent`` if given,
    else the session's own ``User-Agent`` if it has one set, else
    :data:`DEFAULT_USER_AGENT`.

    Raises :class:`QueryError` (a ``requests.HTTPError``) if the service rejects
    the query or doesn't return JSON (for example, a login page), and
    ``KeyError`` if a placeholder has no value in ``params``.
    """
    execute_query = query if params is None else _substitute(query, params)
    post = session.post if session is not None else requests.post
    response = post(
        service_url or DEFAULT_SERVICE_URL,
        data={"query": execute_query, "format": "json"},
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": _user_agent(user_agent, session),
        },
        timeout=timeout,
    )
    if not response.ok:
        raise _query_error(response)
    try:
        result: dict[str, Any] = response.json()
        return result
    except requests.JSONDecodeError:
        content_type = response.headers.get("Content-Type", "unknown content type")
        hint = " after a redirect; the service may require a login" if response.history else ""
        raise QueryError(
            f"Expected JSON results but got {content_type} from {response.url}{hint}",
            response=response,
        ) from None


def _user_agent(user_agent: str | None, session: requests.Session | None) -> str:
    if user_agent is not None:
        return user_agent
    if session is not None:
        session_user_agent = session.headers.get("User-Agent")
        if session_user_agent and session_user_agent != requests.utils.default_user_agent():
            return session_user_agent
    return DEFAULT_USER_AGENT


def _substitute(query: str, params: Mapping[str, Any]) -> str:
    try:
        return Template(query).substitute(params)
    except KeyError as error:
        raise KeyError(
            f"Query placeholder ${error.args[0]} has no value in params"
            " (write a literal $ as $$)"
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
) -> tuple[list[list[Any]], list[str]]:
    """Return (rows, columns) from a SPARQL JSON result, ready for a DataFrame.

    SELECT results give one row per result with string values, and ``None`` for
    missing values. ASK results give a single "boolean" column with one row.
    """
    if "boolean" in query_result:
        return [[query_result["boolean"]]], ["boolean"]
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
    user_agent: str | None = None,
    session: requests.Session | None = None,
) -> tuple[list[list[Any]], list[str]]:
    """Run a query and return (rows, columns) for a pandas or polars DataFrame.

    The arguments are the same as for :func:`run_query`.
    """
    query_result = run_query(
        query,
        params=params,
        service_url=service_url,
        timeout=timeout,
        user_agent=user_agent,
        session=session,
    )
    return convert_response_for_data_frame(query_result)
