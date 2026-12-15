############
mkwikidata
############

Run SPARQL queries on Wikidata or other services

.. code:: python

        query = """
            SELECT ?unicode_charater
            WHERE 
            {
                wd:$id wdt:P487 ?unicode_charater.
            }
        """
        result = mkwikidata.run_query(query, params={ "id": "Q44" }) 
        result # 🍺

Query parameters
================

``$name`` placeholders are replaced with the values in ``params`` as raw text,
so they can stand for any part of a query: an entity id, a number, a variable.
String values need quotes, either in the query (``"$cityName"@en``) or by
passing them through ``mkwikidata.literal()``, which also escapes quotes and
backslashes:

.. code:: python

        query = """
            SELECT ?item
            WHERE
            {
                ?item rdfs:label $cityName.
                ?item wdt:P31/wdt:P279* wd:Q7930989.
            }
        """
        result = mkwikidata.run_query(
            query, params={"cityName": mkwikidata.literal("London", "en")})

If the service rejects a query, ``run_query`` raises ``mkwikidata.QueryError``
(a ``requests.HTTPError``) with the service's reason, for example
``Lexical error at line 5, column 26``.
