import json
import os
import unittest
from unittest import mock

import requests

import mkwikidata

LIVE_TESTS = os.environ.get("MKWIKIDATA_LIVE_TESTS") == "1"
OLD_WIKIDATA_SERVICE_URL = "https://query.wikidata.org/sparql"


def fake_response(status_code=200, body=b"", content_type="application/sparql-results+json",
                  reason="OK", url=mkwikidata.DEFAULT_SERVICE_URL, redirected=False):
    """Build a requests.Response without any network access."""
    response = requests.Response()
    response.status_code = status_code
    response.reason = reason
    response._content = body.encode() if isinstance(body, str) else body
    response.headers["Content-Type"] = content_type
    response.url = url
    response.encoding = "utf-8"
    if redirected:
        response.history = [requests.Response()]
    return response


def json_response(data, **kwargs):
    return fake_response(body=json.dumps(data), **kwargs)


SELECT_RESULT = {
    "head": {"vars": ["item", "label"]},
    "results": {"bindings": [
        {"item": {"type": "uri", "value": "http://www.wikidata.org/entity/Q8486"},
         "label": {"type": "literal", "value": "coffee", "xml:lang": "en"}},
        {"item": {"type": "uri", "value": "http://www.wikidata.org/entity/Q44"}},
    ]},
}


class TestEntityIds(unittest.TestCase):

    def test_get_id_from_url(self):
        cases = {
            "http://www.wikidata.org/entity/Q44": "Q44",
            "https://www.wikidata.org/entity/P31": "P31",
            "http://www.wikidata.org/entity/L7": "L7",
            "http://www.wikidata.org/entity/L7-F4": "L7-F4",
            "http://www.wikidata.org/entity/L7-S1": "L7-S1",
            "https://commons.wikimedia.org/entity/M81321868": "M81321868",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(mkwikidata.get_id_from_url(url), expected)

    def test_get_int_id_from_url(self):
        self.assertEqual(mkwikidata.get_int_id_from_url(
            "http://www.wikidata.org/entity/Q44"), 44)
        self.assertEqual(mkwikidata.get_int_id_from_url(
            "https://commons.wikimedia.org/entity/M81321868"), 81321868)
        # a lexeme form isn't a single number
        self.assertIsNone(mkwikidata.get_int_id_from_url(
            "http://www.wikidata.org/entity/L7-F4"))

    def test_invalid_urls_return_none(self):
        for url in [
            "foo",
            "http://www.wikidata.org/entity/Q44abc",
            "http://www.wikidata.org/entity/Q44/",
            "https://www.wikidata.org/wiki/Q44",
            "http://www.wikidata.org/entity/statement/Q44-0D4A5B6C",
        ]:
            with self.subTest(url=url):
                self.assertIsNone(mkwikidata.get_id_from_url(url))
                self.assertIsNone(mkwikidata.get_int_id_from_url(url))


class TestCoordinates(unittest.TestCase):

    def test_points(self):
        cases = {
            "Point(151.02 -34.01)": (-34.01, 151.02),
            "Point(-10.01 40.04)": (40.04, -10.01),
            # QLever (Wikidata Query Service v2) writes POINT in capitals
            "POINT(-0.127500 51.507222)": (51.507222, -0.1275),
            "Point(+1 -2)": (-2.0, 1.0),
            "Point(1e-05 51.5)": (51.5, 1e-05),
            "Point(10 20)  ": (20.0, 10.0),
            # coordinates on the Moon
            "<http://www.wikidata.org/entity/Q405> Point(-75.04 -86.3)": (-86.3, -75.04),
        }
        for point, expected in cases.items():
            with self.subTest(point=point):
                self.assertEqual(mkwikidata.get_coordinates_from_wd_point(point), expected)

    def test_invalid_points_return_none(self):
        for point in ["foo", "", "Point(1.2.3 4)", "Point(. 4)", "Point(10)",
                      "Point(10 20) trailing", "Point(a b)"]:
            with self.subTest(point=point):
                self.assertIsNone(mkwikidata.get_coordinates_from_wd_point(point))


class TestLiteral(unittest.TestCase):

    def test_literal(self):
        self.assertEqual(mkwikidata.literal("London"), '"London"')
        self.assertEqual(mkwikidata.literal("London", "en"), '"London"@en')
        self.assertEqual(mkwikidata.literal("Beograd", "sr-Latn-RS"), '"Beograd"@sr-Latn-RS')
        self.assertEqual(mkwikidata.literal('a "b" \\ c\nd\re\tf'),
                         '"a \\"b\\" \\\\ c\\nd\\re\\tf"')
        self.assertEqual(mkwikidata.literal(42), '"42"')

    def test_invalid_language_tag(self):
        for lang in ["en } DELETE { ?s ?p ?o } #", "en gb", "-en", "en-"]:
            with self.subTest(lang=lang), self.assertRaises(ValueError):
                mkwikidata.literal("x", lang)


@mock.patch("mkwikidata.requests.post")
class TestRunQueryRequest(unittest.TestCase):

    def test_default_request(self, post):
        post.return_value = json_response(SELECT_RESULT)

        result = mkwikidata.run_query("SELECT * WHERE { ?s ?p ?o }")

        self.assertEqual(result, SELECT_RESULT)
        post.assert_called_once_with(
            mkwikidata.DEFAULT_SERVICE_URL,
            data={"query": "SELECT * WHERE { ?s ?p ?o }", "format": "json"},
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": mkwikidata.DEFAULT_USER_AGENT,
            },
            timeout=60,
        )

    def test_default_service_is_new_wikidata_endpoint(self, post):
        self.assertEqual(mkwikidata.DEFAULT_SERVICE_URL,
                         "https://query-next.wikidata.org/sparql")

    def test_options(self, post):
        post.return_value = json_response(SELECT_RESULT)

        mkwikidata.run_query("ASK {}", service_url="https://example.org/sparql",
                             timeout=5, user_agent="my-bot/1.0 (me@example.org)")

        args, kwargs = post.call_args
        self.assertEqual(args, ("https://example.org/sparql",))
        self.assertEqual(kwargs["timeout"], 5)
        self.assertEqual(kwargs["headers"]["User-Agent"], "my-bot/1.0 (me@example.org)")

    def test_params_are_substituted(self, post):
        post.return_value = json_response(SELECT_RESULT)

        mkwikidata.run_query("SELECT ?x WHERE { wd:$id wdt:P31 ?x } LIMIT $n",
                             params={"id": "Q8486", "n": 5})

        self.assertEqual(post.call_args.kwargs["data"]["query"],
                         "SELECT ?x WHERE { wd:Q8486 wdt:P31 ?x } LIMIT 5")

    def test_query_without_params_is_sent_unchanged(self, post):
        # SPARQL allows $name variables, and $ can appear inside strings
        post.return_value = json_response(SELECT_RESULT)
        query = 'SELECT $s WHERE { $s rdfs:label "US$"@en }'

        mkwikidata.run_query(query)

        self.assertEqual(post.call_args.kwargs["data"]["query"], query)

    def test_double_dollar_is_a_literal_dollar_with_params(self, post):
        post.return_value = json_response(SELECT_RESULT)

        mkwikidata.run_query('SELECT ?s WHERE { ?s rdfs:label "US$$"@en; wdt:P31 wd:$id }',
                             params={"id": "Q5"})

        self.assertEqual(post.call_args.kwargs["data"]["query"],
                         'SELECT ?s WHERE { ?s rdfs:label "US$"@en; wdt:P31 wd:Q5 }')

    def test_missing_param_raises_key_error(self, post):
        with self.assertRaises(KeyError) as ctx:
            mkwikidata.run_query("SELECT ?x WHERE { wd:$id ?p ?x }", params={})
        self.assertIn("$id", str(ctx.exception))
        post.assert_not_called()


@mock.patch("mkwikidata.requests.post")
class TestRunQueryErrors(unittest.TestCase):

    def assert_query_error(self, post, response, *expected_parts):
        post.return_value = response
        with self.assertRaises(mkwikidata.QueryError) as ctx:
            mkwikidata.run_query("SELECT * WHERE { ?s ?p ?o }")
        error = ctx.exception
        self.assertIsInstance(error, requests.HTTPError)
        self.assertIs(error.response, response)
        for part in expected_parts:
            self.assertIn(part, str(error))
        return str(error)

    def test_qlever_json_error(self, post):
        # Wikidata Query Service v2
        body = {"errorType": "parse_error",
                "message": "Lexical error at line 1, column 39.",
                "details": {"line": 1, "column": 31}}
        message = self.assert_query_error(
            post, json_response(body, status_code=400, reason="Bad Request",
                                content_type="application/json"),
            "400 Bad Request: Lexical error at line 1, column 39.")
        self.assertNotIn("errorType", message)

    def test_blazegraph_stack_trace_error(self, post):
        # Wikidata Query Service v1
        body = (
            "SPARQL-QUERY: queryStr=SELECT ...\n"
            "java.util.concurrent.ExecutionException: org.openrdf.query.MalformedQueryException:"
            " Lexical error at line 5, column 26.\n"
            "\tat java.util.concurrent.FutureTask.report(FutureTask.java:122)\n"
        )
        message = self.assert_query_error(
            post, fake_response(400, body, "text/plain", "Bad Request"),
            "400 Bad Request:", "Lexical error at line 5, column 26.")
        self.assertNotIn("FutureTask", message)

    def test_long_html_error_is_truncated(self, post):
        body = "<html>" + "x" * 5000 + "</html>"
        message = self.assert_query_error(
            post, fake_response(503, body, "text/html", "Service Unavailable"),
            "503 Service Unavailable:")
        self.assertTrue(message.endswith("..."))
        self.assertLess(len(message), 1100)

    def test_empty_error_body(self, post):
        message = self.assert_query_error(
            post, fake_response(429, b"", "text/plain", "Too Many Requests"))
        self.assertEqual(message, "429 Too Many Requests")

    def test_login_page_after_redirect(self, post):
        self.assert_query_error(
            post,
            fake_response(200, "<html>Log in</html>", "text/html; charset=UTF-8",
                          url="https://example.org/Special:UserLogin", redirected=True),
            "text/html", "Special:UserLogin", "require a login")

    def test_non_json_without_redirect(self, post):
        message = self.assert_query_error(
            post, fake_response(200, "not json", "text/plain"), "text/plain")
        self.assertNotIn("login", message)


class TestDataFrame(unittest.TestCase):

    def test_convert_select_result(self):
        rows, columns = mkwikidata.convert_response_for_data_frame(SELECT_RESULT)

        self.assertEqual(columns, ["item", "label"])
        self.assertEqual(rows, [
            ["http://www.wikidata.org/entity/Q8486", "coffee"],
            ["http://www.wikidata.org/entity/Q44", None],  # missing value
        ])

    def test_convert_empty_result(self):
        result = {"head": {"vars": ["item"]}, "results": {"bindings": []}}
        self.assertEqual(mkwikidata.convert_response_for_data_frame(result), ([], ["item"]))

    def test_convert_ask_result(self):
        for value in (True, False):
            with self.subTest(value=value):
                self.assertEqual(
                    mkwikidata.convert_response_for_data_frame({"head": {}, "boolean": value}),
                    ([[value]], ["boolean"]))

    @mock.patch("mkwikidata.requests.post")
    def test_run_query_for_dataframe(self, post):
        post.return_value = json_response(SELECT_RESULT)

        rows, columns = mkwikidata.run_query_for_dataframe(
            "SELECT ?item ?label WHERE { wd:$id rdfs:label ?label }", params={"id": "Q8486"},
            service_url="https://example.org/sparql", timeout=5, user_agent="my-bot/1.0")

        self.assertEqual(columns, ["item", "label"])
        self.assertEqual(len(rows), 2)
        args, kwargs = post.call_args
        self.assertEqual(args, ("https://example.org/sparql",))
        self.assertEqual(kwargs["data"]["query"],
                         "SELECT ?item ?label WHERE { wd:Q8486 rdfs:label ?label }")
        self.assertEqual(kwargs["timeout"], 5)
        self.assertEqual(kwargs["headers"]["User-Agent"], "my-bot/1.0")


class TestSession(unittest.TestCase):

    def setUp(self):
        self.session = requests.Session()
        patcher = mock.patch.object(self.session, "post",
                                    return_value=json_response(SELECT_RESULT))
        self.session_post = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.session.close)

    def user_agent_sent(self):
        return self.session_post.call_args.kwargs["headers"]["User-Agent"]

    @mock.patch("mkwikidata.requests.post")
    def test_query_goes_through_session(self, post):
        result = mkwikidata.run_query("SELECT * WHERE { wd:$id ?p ?o }", params={"id": "Q8486"},
                                      session=self.session, timeout=5)

        self.assertEqual(result, SELECT_RESULT)
        post.assert_not_called()
        self.session_post.assert_called_once_with(
            mkwikidata.DEFAULT_SERVICE_URL,
            data={"query": "SELECT * WHERE { wd:Q8486 ?p ?o }", "format": "json"},
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": mkwikidata.DEFAULT_USER_AGENT,
            },
            timeout=5,
        )

    def test_session_is_reused_and_left_open(self):
        with mock.patch.object(self.session, "close") as close:
            for _ in range(3):
                mkwikidata.run_query("ASK {}", session=self.session)
        self.assertEqual(self.session_post.call_count, 3)
        close.assert_not_called()

    def test_session_without_own_user_agent_gets_default(self):
        # a new Session has requests' generic "python-requests/x.y" User-Agent
        mkwikidata.run_query("ASK {}", session=self.session)
        self.assertEqual(self.user_agent_sent(), mkwikidata.DEFAULT_USER_AGENT)

    def test_session_user_agent_is_kept(self):
        self.session.headers["User-Agent"] = "my-bot/1.0 (me@example.org)"
        mkwikidata.run_query("ASK {}", session=self.session)
        self.assertEqual(self.user_agent_sent(), "my-bot/1.0 (me@example.org)")

    def test_user_agent_argument_wins_over_session(self):
        self.session.headers["User-Agent"] = "my-bot/1.0 (me@example.org)"
        mkwikidata.run_query("ASK {}", session=self.session, user_agent="other/2.0")
        self.assertEqual(self.user_agent_sent(), "other/2.0")

    def test_run_query_for_dataframe_uses_session(self):
        _rows, columns = mkwikidata.run_query_for_dataframe("SELECT * {}", session=self.session)
        self.assertEqual(columns, ["item", "label"])
        self.session_post.assert_called_once()


@mock.patch("mkwikidata.requests.post")
class TestDefaultUserAgent(unittest.TestCase):

    def test_changing_default_user_agent_takes_effect(self, post):
        post.return_value = json_response(SELECT_RESULT)
        with mock.patch.object(mkwikidata, "DEFAULT_USER_AGENT", "my-app/3.0"):
            mkwikidata.run_query("ASK {}")
        self.assertEqual(post.call_args.kwargs["headers"]["User-Agent"], "my-app/3.0")


@unittest.skipUnless(LIVE_TESTS, "set MKWIKIDATA_LIVE_TESTS=1 to run tests against live services")
class TestLiveWikidata(unittest.TestCase):

    def test_run_query(self):
        query = """
            SELECT ?unicode_character
            WHERE
            {
                wd:$id wdt:P487 ?unicode_character.
            }
        """
        result = mkwikidata.run_query(query, params={"id": "Q8486"})  # coffee
        values = [row["unicode_character"]["value"] for row in result["results"]["bindings"]]
        self.assertIn("☕", values)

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

    def test_dollar_variable_without_params(self):
        result = mkwikidata.run_query("SELECT $s WHERE { $s wdt:P31 wd:Q5 } LIMIT 1")
        self.assertEqual(len(result["results"]["bindings"]), 1)

    def test_ask_query_for_dataframe(self):
        self.assertEqual(
            mkwikidata.run_query_for_dataframe("ASK { wd:Q44 wdt:P279 ?x }"),  # beer
            ([[True]], ["boolean"]))

    def test_session_with_retries(self):
        from requests.adapters import HTTPAdapter
        from urllib3.util import Retry

        with requests.Session() as session:
            session.mount("https://", HTTPAdapter(max_retries=Retry(
                total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=["POST"])))
            for qid, character in [("Q8486", "☕"), ("Q8486", "☕")]:
                result = mkwikidata.run_query(
                    "SELECT ?c WHERE { wd:$id wdt:P487 ?c }", params={"id": qid},
                    session=session)
                self.assertIn(character, [row["c"]["value"]
                                          for row in result["results"]["bindings"]])

    def test_invalid_query_raises_query_error(self):
        for service_url in (mkwikidata.WIKIDATA_SERVICE_URL, OLD_WIKIDATA_SERVICE_URL):
            with self.subTest(service_url=service_url):
                with self.assertRaises(mkwikidata.QueryError) as ctx:
                    mkwikidata.run_query("SELECT ?x WHERE { ?x rdfs:label London @en. }",
                                         service_url=service_url)
                self.assertIn("Lexical error", str(ctx.exception))
                response = ctx.exception.response
                assert response is not None
                self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
