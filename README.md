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

## Wikimedia Commons

Files on [Wikimedia Commons](https://commons.wikimedia.org/) have structured
data, such as what the file depicts, when it was taken and where the camera was.
Each file has a media id: `M` followed by the file's page id, which is shown
under "Page information" on the file page.

This example uses the photo
[2018-07-03 Zakopane from air 05.jpg](https://commons.wikimedia.org/wiki/File:2018-07-03_Zakopane_from_air_05.jpg),
whose media id is `M88145782`. It queries
[QLever's Wikimedia Commons service](https://qlever.dev/wikimedia-commons), which
needs no login but doesn't predefine prefixes, so the query declares them:

```python
commons_query = """
PREFIX sdc: <https://commons.wikimedia.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT ?depicts ?date ?camera_location
WHERE
{
    sdc:$media_id wdt:P180 ?depicts;          # depicts
                  wdt:P571 ?date;             # inception (date taken)
                  wdt:P1259 ?camera_location. # coordinates of the point of view
}
"""
result = mkwikidata.run_query(
    commons_query,
    params={"media_id": "M88145782"},
    service_url="https://qlever.dev/api/wikimedia-commons",
)
photo = result["results"]["bindings"][0]

mkwikidata.get_id_from_url(photo["depicts"]["value"])
# 'Q144786'
photo["date"]["value"]
# '2018-07-03T00:00:00Z'
mkwikidata.get_coordinates_from_wd_point(photo["camera_location"]["value"])
# (49.293889, 19.960833)
```

What the photo depicts is a Wikidata item, so its name comes from Wikidata:

```python
label_query = """
SELECT ?label
WHERE
{
    wd:$id rdfs:label ?label.
    FILTER(lang(?label) = "en")
}
"""
result = mkwikidata.run_query(label_query, params={"id": "Q144786"})
result["results"]["bindings"][0]["label"]["value"]
# 'Zakopane'
```

The official
[Wikimedia Commons Query Service](https://commons-query.wikimedia.org/)
(`https://commons-query.wikimedia.org/sparql`) requires logging in with a
Wikimedia account, so `run_query` can't use it directly: without a login it
raises `QueryError` saying it got a login page instead of results.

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
