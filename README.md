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
result = mkwikidata.run_query(query, params={"id": "Q44"})  # Q44 is beer

[row["character"]["value"] for row in result["results"]["bindings"]]
# ['🍻', '🍺']
```

`run_query` returns the service's response in the standard
[SPARQL JSON results format](https://www.w3.org/TR/sparql11-results-json/):
column names are in `result["head"]["vars"]` and rows are in
`result["results"]["bindings"]`.

## Query parameters

`$name` placeholders are replaced with the values in `params` as raw text, so
they can stand for any part of a query: an entity id, a number, a variable.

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

With pandas:

```python
import pandas as pd

rows, columns = mkwikidata.run_query_for_dataframe(query, params=params)
df = pd.DataFrame(rows, columns=columns)
#                                     item itemLabel                        coord
# 0     http://www.wikidata.org/entity/Q84    London  Point(-0.1275 51.507222222)
# 1  http://www.wikidata.org/entity/Q92561    London      Point(-81.2497 42.9837)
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
# │ http://www.wikidata.org/entity… ┆ London    ┆ Point(-0.1275 51.507222222) │
# │ http://www.wikidata.org/entity… ┆ London    ┆ Point(-81.2497 42.9837)     │
# └─────────────────────────────────┴───────────┴─────────────────────────────┘
```

## Helpers for Wikidata values

```python
mkwikidata.get_id_from_url("http://www.wikidata.org/entity/Q84")      # 'Q84'
mkwikidata.get_int_id_from_url("http://www.wikidata.org/entity/Q84")  # 84

# Coordinates come back as "Point(longitude latitude)"; this returns (latitude, longitude)
mkwikidata.get_coordinates_from_wd_point("Point(-0.1275 51.507222222)")
# (51.507222222, -0.1275)
```

Each helper returns `None` if the value doesn't match the expected format.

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

## Development

See [README_DEV.txt](README_DEV.txt) for setting up a development environment,
running the tests and publishing.

## License

MIT
