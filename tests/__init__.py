import unittest
from unittest import mock

import requests

import mkwikidata


class TestStringMethods(unittest.TestCase):

    def test_get_wd_id_from_url(self):
        self.assertEqual(mkwikidata.get_id_from_url(
            "http://www.wikidata.org/entity/Q44"), 'Q44')
        self.assertEqual(mkwikidata.get_id_from_url(
            "https://commons.wikimedia.org/entity/M81321868"), 'M81321868')

    def test_get_int_id_from_url(self):
        self.assertEqual(mkwikidata.get_int_id_from_url(
            "http://www.wikidata.org/entity/Q44"), 44)
        self.assertEqual(mkwikidata.get_int_id_from_url(
            "https://commons.wikimedia.org/entity/M81321868"), 81321868)

    def test_get_coordinates_south_east_from_wd_point(self):
        (lat, lng) = mkwikidata.get_coordinates_from_wd_point(
            "Point(151.02 -34.01)")
        self.assertEqual(lat, -34.01)
        self.assertEqual(lng, 151.02)

    def test_get_coordinates_north_west_from_wd_point(self):
        (lat, lng) = mkwikidata.get_coordinates_from_wd_point(
            "Point(-10.01 40.04)")
        self.assertEqual(lat, 40.04)
        self.assertEqual(lng, -10.01)

    def test_run_query(self):

        # get the Unicode character for coffee
        query = """
            SELECT ?unicode_character
            WHERE
            {
                wd:$id wdt:P487 ?unicode_character.
            }
        """
        result = mkwikidata.run_query(query, params={"id": "Q8486"})
        values = [row["unicode_character"]["value"]
                  for row in result["results"]["bindings"]]
        self.assertIn("☕", values)

    def test_invalid_inputs_return_none(self):
        self.assertIsNone(mkwikidata.get_coordinates_from_wd_point("foo"))
        self.assertIsNone(mkwikidata.get_id_from_url("foo"))
        self.assertIsNone(mkwikidata.get_int_id_from_url("foo"))

    def test_convert_response_for_data_frame(self):
        test_query_result = {'head': {'vars': ['unicode_charater', 'optional_field']}, 'results': {
            'bindings': [{'unicode_charater': {'type': 'literal', 'value': '🍺'}}]}}

        (result, columns) = mkwikidata.convert_response_for_data_frame(test_query_result)

        self.assertEqual(len(columns), 2)
        self.assertEqual(columns[0], "unicode_charater")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "🍺")

    def test_literal(self):
        self.assertEqual(mkwikidata.literal("London"), '"London"')
        self.assertEqual(mkwikidata.literal("London", "en"), '"London"@en')
        self.assertEqual(mkwikidata.literal('a "b" \\ c\nd'),
                         '"a \\"b\\" \\\\ c\\nd"')

    def test_run_query_with_string_param(self):
        # https://github.com/maxim75/mkwikidata/issues/1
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
        items = [row["item"]["value"] for row in result["results"]["bindings"]]
        self.assertIn("http://www.wikidata.org/entity/Q84", items)

    def test_invalid_query_raises_query_error_with_reason(self):
        with self.assertRaises(mkwikidata.QueryError) as ctx:
            mkwikidata.run_query("SELECT ?x WHERE { ?x rdfs:label London @en. }")
        self.assertIsInstance(ctx.exception, requests.HTTPError)
        self.assertIn("Lexical error", str(ctx.exception))
        self.assertEqual(ctx.exception.response.status_code, 400)

    def test_get_coordinates_from_uppercase_wkt_point(self):
        # QLever writes WKT points as POINT(...)
        self.assertEqual(mkwikidata.get_coordinates_from_wd_point(
            "POINT(19.960833 49.293889)"), (49.293889, 19.960833))

    def test_non_json_response_raises_query_error(self):
        login_page = requests.Response()
        login_page.status_code = 200
        login_page.headers["Content-Type"] = "text/html; charset=UTF-8"
        login_page._content = b"<html>Log in</html>"
        login_page.url = "https://example.org/Special:UserLogin"
        login_page.history = [requests.Response()]

        with mock.patch("mkwikidata.requests.post", return_value=login_page):
            with self.assertRaises(mkwikidata.QueryError) as ctx:
                mkwikidata.run_query("SELECT * WHERE { ?s ?p ?o }")
        message = str(ctx.exception)
        self.assertIn("text/html", message)
        self.assertIn("Special:UserLogin", message)
        self.assertIn("require a login", message)


if __name__ == '__main__':
    unittest.main()
