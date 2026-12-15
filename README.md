# mkwikidata

[![PyPI](https://img.shields.io/pypi/v/mkwikidata)](https://pypi.org/project/mkwikidata/)
[![Tests](https://github.com/maxim75/mkwikidata/actions/workflows/tests.yml/badge.svg)](https://github.com/maxim75/mkwikidata/actions/workflows/tests.yml)

Run SPARQL queries on [Wikidata](https://www.wikidata.org/) or any other SPARQL
service, with simple query parameters and an easy path to a pandas DataFrame.

## Installation

```bash
pip install mkwikidata
```

Requires Python 3.11 or newer.

## Quick start

```python
import mkwikidata

query = """
SELECT ?character
WHERE
{
    wd:$id wdt:P487 ?character.
}
"""
result = mkwikidata.run_query(query, params={"id": "Q8486"})  # Q8486 is coffee

[row["character"]["value"] for row in result["results"]["bindings"]]
# ['☕']
```

`run_query` returns the service's response in the standard
[SPARQL JSON results format](https://www.w3.org/TR/sparql11-results-json/):
column names are in `result["head"]["vars"]` and rows are in
`result["results"]["bindings"]`.

## Query parameters

`$name` placeholders are replaced with the values in `params` as raw text, so
they can stand for any part of a query: an entity id, a number, a variable.
When you pass `params`, write a literal `$` as `$$`. Without `params`, the query
is sent unchanged, so `$` can be used freely, for example in SPARQL's `$var`
variables. A placeholder with no value in `params` raises `KeyError`.

String values need quotes, either in the query (`"$cityName"@en`) or by passing
them through `mkwikidata.literal()`, which also escapes quotes and backslashes:

```python
query = """
SELECT DISTINCT ?item ?itemLabel ?coord
WHERE
{
    ?item rdfs:label $cityName;
          wdt:P31/wdt:P279* wd:Q515;
          wdt:P625 ?coord.
    SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""
params = {"cityName": mkwikidata.literal("London", "en")}  # "London"@en
result = mkwikidata.run_query(query, params=params)
```

## pandas and polars DataFrames

`run_query_for_dataframe` returns the rows and column names, ready for a
pandas or polars DataFrame (install either separately, e.g. `pip install pandas`
or `pip install polars`). Values are strings, and missing values are `None`.
An `ASK` query gives a single `boolean` column with one row.

With pandas:

```python
import pandas as pd

rows, columns = mkwikidata.run_query_for_dataframe(query, params=params)
df = pd.DataFrame(rows, columns=columns)
#                                     item itemLabel                        coord
# 0     http://www.wikidata.org/entity/Q84    London   POINT(-0.127500 51.507222)
# 1  http://www.wikidata.org/entity/Q92561    London  POINT(-81.249700 42.983700)
```

With polars, pass the column names as `schema` and say that the data is in rows:

```python
import polars as pl

rows, columns = mkwikidata.run_query_for_dataframe(query, params=params)
df = pl.DataFrame(rows, schema=columns, orient="row")
# shape: (2, 3)
# ┌─────────────────────────────────┬───────────┬─────────────────────────────┐
# │ item                            ┆ itemLabel ┆ coord                       │
# │ ---                             ┆ ---       ┆ ---                         │
# │ str                             ┆ str       ┆ str                         │
# ╞═════════════════════════════════╪═══════════╪═════════════════════════════╡
# │ http://www.wikidata.org/entity… ┆ London    ┆ POINT(-0.127500 51.507222)  │
# │ http://www.wikidata.org/entity… ┆ London    ┆ POINT(-81.249700 42.983700) │
# └─────────────────────────────────┴───────────┴─────────────────────────────┘
```

## Helpers for Wikidata values

```python
mkwikidata.get_id_from_url("http://www.wikidata.org/entity/Q84")      # 'Q84'
mkwikidata.get_int_id_from_url("http://www.wikidata.org/entity/Q84")  # 84
mkwikidata.get_id_from_url("http://www.wikidata.org/entity/L7-F4")    # 'L7-F4' (a lexeme form)

# Coordinates come back as "POINT(longitude latitude)"; this returns (latitude, longitude)
mkwikidata.get_coordinates_from_wd_point("POINT(-0.127500 51.507222)")
# (51.507222, -0.1275)

# Coordinates on another globe start with the globe's IRI, which is ignored
mkwikidata.get_coordinates_from_wd_point(
    "<http://www.wikidata.org/entity/Q405> Point(-75.04 -86.3)")  # on the Moon
# (-86.3, -75.04)
```

Each helper returns `None` if the value doesn't match the expected format.
`get_int_id_from_url` also returns `None` for ids that aren't a single number,
such as lexeme forms.

## Wikidata endpoints

Wikidata is
[moving its query service to a new backend](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/WDQS_backend_update/Migrate),
and `run_query` uses the new main endpoint by default. Scholarly articles are
in a separate endpoint:

| Data | New endpoint (default) | Old endpoint (until June 2027) |
| --- | --- | --- |
| Main | `mkwikidata.WIKIDATA_SERVICE_URL`<br>`https://query-next.wikidata.org/sparql` | `https://query.wikidata.org/sparql` |
| Scholarly articles | `mkwikidata.WIKIDATA_SCHOLARLY_SERVICE_URL`<br>`https://query-scholarly-next.wikidata.org/sparql` | `https://query-scholarly.wikidata.org/sparql` |

```python
query = """
SELECT ?article
WHERE
{
    ?article wdt:P356 "10.1038/NATURE14539".  # DOI
}
"""
result = mkwikidata.run_query(
    query, service_url=mkwikidata.WIKIDATA_SCHOLARLY_SERVICE_URL)
result["results"]["bindings"][0]["article"]["value"]
# 'http://www.wikidata.org/entity/Q28018765'
```

The new endpoints follow standard SPARQL 1.1, so queries that use features of
the old backend, such as `wikibase:mwapi`, query hints or `wikibase:around`,
need rewriting; the migration page lists them. Until a query is rewritten, or
if the new endpoint gives a different result, pass an old endpoint as
`service_url`.

One known difference (December 2026): the new endpoints return characters
outside Unicode's Basic Multilingual Plane, such as most emoji, as `��`. The old
endpoints return them correctly.

## Other SPARQL services

Pass `service_url` to query a service other than Wikidata:

```python
query = """
SELECT ?label
WHERE
{
    <http://dbpedia.org/resource/Beer> rdfs:label ?label.
    FILTER(lang(?label) = "en")
}
"""
result = mkwikidata.run_query(query, service_url="https://dbpedia.org/sparql")
result["results"]["bindings"][0]["label"]["value"]
# 'Beer'
```

## Errors and options

If the service rejects a query, `run_query` raises `mkwikidata.QueryError` (a
subclass of `requests.HTTPError`) with the service's reason, for example
`Lexical error at line 5, column 26`. It also raises `QueryError` if the service
answers with something other than JSON results, such as a login page. The
response is available as `error.response`.

`run_query` and `run_query_for_dataframe` also accept these keyword arguments:

- `timeout`: seconds to wait for the service (default 60).
- `user_agent`: the `User-Agent` header to send. The default identifies
  mkwikidata, as the
  [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy)
  asks. If you run many queries, set your own with a way to contact you.
- `session`: a `requests.Session` to send the query with (see below).

## Sessions: faster queries and retries

By default each query opens a new connection. To run many queries, pass a
`requests.Session`: it keeps the connection open between queries, which saves
the connection setup each time (about a quarter of the time per query to
Wikidata in a quick test).

```python
import requests

with requests.Session() as session:
    for qid in ["Q8486", "Q44"]:
        result = mkwikidata.run_query(
            "SELECT ?label WHERE { wd:$id rdfs:label ?label. FILTER(lang(?label) = \"en\") }",
            params={"id": qid},
            session=session,
        )
        print(result["results"]["bindings"][0]["label"]["value"])
# coffee
# beer
```

A session also lets you use everything `requests` supports, such as proxies,
cookies, authentication for services that need a login, or retrying when
Wikidata answers "429 Too Many Requests" or has a temporary error. Retries wait
longer each time, and as long as the service's `Retry-After` header asks:

```python
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

session = requests.Session()
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=5,
    backoff_factor=1,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["POST"],  # mkwikidata sends queries as POST requests
)))
result = mkwikidata.run_query(query, session=session)
```

The session stays yours: mkwikidata doesn't close it. If you set a
`User-Agent` on the session, mkwikidata sends it, unless you pass `user_agent`.

## Development

See [README_DEV.txt](README_DEV.txt) for setting up a development environment,
running the tests and publishing.

## License

MIT
