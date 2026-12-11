#!/usr/bin/env python3
"""Self-test for docs_coverage.py. Standard library only: python scripts/test_docs_coverage.py

Every test builds a tiny schema and a tiny docs tree in memory or in a temporary
folder. Nothing touches the network or the real docs.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_coverage as dc  # noqa: E402


def schema(paths: dict, **extra) -> dict:
    return {"openapi": "3.0.3", "info": {"title": "T", "version": "1"}, "paths": paths, **extra}


def op(params=None, body=None, response=None, status="200", **extra) -> dict:
    out: dict = {"responses": {status: {"description": "ok"}}}
    if params:
        out["parameters"] = params
    if body:
        out["requestBody"] = {"content": {"application/json": {"schema": body}}}
    if response:
        out["responses"][status]["content"] = {"application/json": {"schema": response}}
    out.update(extra)
    return out


def obj(*names: str) -> dict:
    return {"type": "object", "properties": {n: {"type": "string"} for n in names}}


class Tree:
    """A throwaway docs folder: docs.json plus .mdx files."""

    def __init__(self, nav_pages: list | dict, files: dict[str, str], mintignore: str | None = None):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        nav = nav_pages if isinstance(nav_pages, dict) else {"groups": [{"group": "g", "pages": nav_pages}]}
        (self.root / "docs.json").write_text(json.dumps({"navigation": nav}), encoding="utf-8")
        for rel, text in files.items():
            f = self.root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8", newline="")
        if mintignore is not None:
            (self.root / ".mintignore").write_text(mintignore, encoding="utf-8")

    def run(self, doc: dict, allow: dict | None = None) -> dict:
        return dc.analyse(doc, self.root, dc.Allow(allow or {}, "test"))

    def close(self) -> None:
        self._tmp.cleanup()


def codes(result: dict) -> list[tuple[str, str]]:
    return sorted((i["code"], i["subject"]) for i in result["issues"])


REF_PAGE = """---
title: x
---

## Endpoint

```
GET https://api.futuur.com/v2.0/things/
```

<ParamField query="limit" type="integer">n</ParamField>

<ResponseField name="id" type="integer">id</ResponseField>
"""


class Keys(unittest.TestCase):
    def test_trailing_slash_version_and_param_names_are_ignored(self):
        k = dc.endpoint_key
        self.assertEqual(k("get", "/v2.0/events/{id}/"), k("GET", "/events/{event_id}"))
        self.assertEqual(k("GET", "/events/:id/"), k("GET", "/events/{id}"))
        self.assertEqual(k("GET", "/events/<id>/?a=1"), "GET /events/{}")
        self.assertNotEqual(k("GET", "/events/"), k("POST", "/events/"))
        self.assertEqual(k("GET", "/"), "GET /")

    def test_example_value_resolves_only_to_a_template(self):
        keys = {"GET /events/{}", "GET /me/avatar", "GET /me/{}"}
        self.assertEqual(dc.resolve_key("GET /events/123", keys), "GET /events/{}")
        self.assertEqual(dc.resolve_key("GET /me/avatar", keys), "GET /me/avatar")  # exact wins
        self.assertEqual(dc.resolve_key("GET /me/foo", keys), "GET /me/foo")  # made up: stays an orphan
        self.assertEqual(dc.resolve_key("POST /events/123", keys), "POST /events/123")

    def test_path_param_position(self):
        self.assertEqual(dc.path_param_index("/v2.0/me/session-delegations/{delegation_id}/", "delegation_id"), 2)
        self.assertEqual(dc.placeholder_positions("/v2.0/me/session-delegations/{id}/"), [2])


class PageDeclarations(unittest.TestCase):
    def keys(self, rel: str, text: str) -> set[str]:
        return set(dc.Page(rel, text).declared)

    def test_fence_heading_frontmatter(self):
        self.assertEqual(self.keys("a/b", "```\nGET https://api.futuur.com/v2.0/x/\n```\n"), {"GET /x"})
        self.assertEqual(self.keys("a/b", "### `POST /v2.0/y/{id}/` does it\n"), {"POST /y/{}"})
        self.assertEqual(self.keys("a/b", '---\napi: "PUT /z/"\n---\nbody\n'), {"PUT /z"})

    def test_prose_and_non_first_fence_lines_do_not_declare(self):
        self.assertEqual(self.keys("a/b", "Call `GET /x/` to read it.\n"), set())
        self.assertEqual(self.keys("api-reference/b", "Call `GET /x/` to read it.\n"), set())
        self.assertEqual(self.keys("a/b", "```\n# comment\nGET /x/\n```\n"), set())  # first non-blank line only is checked: '# comment'

    def test_table_rows_count_on_api_pages_only(self):
        row = "| [`POST /me/safe/`](#r) | Register |\n"
        self.assertEqual(self.keys("api-reference/me/safe", row), {"POST /me/safe"})
        self.assertEqual(self.keys("guides/x", row), set())

    def test_other_hosts_are_not_ours(self):
        self.assertEqual(self.keys("a/b", "```\nPOST https://rpc.example.com/v1/\n```\n"), set())
        self.assertEqual(self.keys("a/b", "```\nPOST https://staging.futuur.com/v2.0/q/\n```\n"), {"POST /q"})

    def test_crlf_pages(self):
        text = "---\r\ntitle: x\r\n---\r\n\r\n```\r\nGET /x/\r\n```\r\n"
        self.assertEqual(self.keys("a/b", text), {"GET /x"})


class Evidence(unittest.TestCase):
    def tok(self, text: str) -> dc.Tokens:
        return dc.Tokens(text)

    def test_attribute_kind_matters(self):
        t = self.tok('<ParamField query="market" type="integer">x</ParamField>\n<ResponseField name="id">y</ResponseField>')
        self.assertTrue(t.mentions("query", "market"))
        self.assertFalse(t.mentions("response", "market"))  # a query parameter does not document a response field
        self.assertFalse(t.mentions("body", "market"))
        self.assertTrue(t.mentions("response", "id"))
        self.assertFalse(t.mentions("body", "id"))

    def test_prose_words_do_not_count_but_code_json_tables_do(self):
        self.assertFalse(self.tok("The limit of results is large.").mentions("query", "limit"))
        self.assertTrue(self.tok("Use `limit` to cap it.").mentions("query", "limit"))
        self.assertTrue(self.tok('{ "limit": 5 }').mentions("body", "limit"))
        self.assertTrue(self.tok("| `limit` | integer | cap |").mentions("query", "limit"))
        self.assertTrue(self.tok("GET /x/?limit=5&offset=1").mentions("query", "offset"))
        self.assertFalse(self.tok("order_intent_signature is a hex string").mentions("body", "signature"))

    def test_headers_ignore_case(self):
        self.assertTrue(self.tok("curl -H 'x-api-key: abc'").mentions("header", "X-API-Key"))
        self.assertTrue(self.tok('<ParamField header="X-Api-Key" type="string">k</ParamField>').mentions("header", "x-api-key"))

    def test_no_body_statement(self):
        self.assertTrue(self.tok("This endpoint does not accept a request body.").no_body)
        self.assertFalse(self.tok("Send a body.").no_body)


class Sections(unittest.TestCase):
    PAGE = """## Read

```
GET https://api.futuur.com/v2.0/a/
```

<ParamField query="shared_name" type="string">only for GET</ParamField>

## Write

```
POST https://api.futuur.com/v2.0/a/
```

<ParamField body="own_name" type="string">x</ParamField>
"""

    def page(self, text: str | None = None) -> dc.Page:
        p = dc.Page("api-reference/a", text or self.PAGE)
        p.bind({"GET /a", "POST /a"})
        return p

    def test_request_fields_stay_in_their_section(self):
        p = self.page()
        self.assertTrue(p.view("GET /a").mentions("query", "shared_name"))
        self.assertFalse(p.view("POST /a").mentions("query", "shared_name"))
        self.assertTrue(p.view("POST /a").mentions("body", "own_name"))
        self.assertFalse(p.view("GET /a").mentions("body", "own_name"))

    def test_intro_text_is_shared(self):
        p = self.page("Intro mentions `common`.\n\n" + self.PAGE)
        self.assertTrue(p.view("GET /a").mentions("query", "common"))
        self.assertTrue(p.view("POST /a").mentions("query", "common"))

    def test_same_body_as_above_reads_the_whole_page(self):
        p = self.page(self.PAGE.replace("<ParamField body=\"own_name\"", "Takes the same body as above.\n\n<ParamField body=\"own_name\""))
        self.assertTrue(p.view("POST /a").mentions("query", "shared_name"))

    def test_single_endpoint_page_reads_everything(self):
        p = dc.Page("api-reference/t", REF_PAGE)
        p.bind({"GET /things"})
        self.assertTrue(p.view("GET /things").mentions("query", "limit"))


class Analyse(unittest.TestCase):
    def setUp(self):
        self.trees: list[Tree] = []

    def tearDown(self):
        for t in self.trees:
            t.close()

    def tree(self, *a, **k) -> Tree:
        t = Tree(*a, **k)
        self.trees.append(t)
        return t

    THINGS = schema({"/things/": {"get": op(
        params=[{"name": "limit", "in": "query"}, {"name": "missing_q", "in": "query"}],
        response=obj("id", "missing_r"))}})

    def test_documented_and_missing_fields(self):
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": REF_PAGE})
        r = t.run(self.THINGS)
        self.assertEqual(codes(r), [("MISSING_FIELD", "GET /things/ query:missing_q"),
                                    ("MISSING_FIELD", "GET /things/ response:missing_r")])
        self.assertEqual(r["coverage"]["endpoints"]["documented"], 1)
        self.assertEqual((r["coverage"]["fields"]["documented"], r["coverage"]["fields"]["total"]), (2, 4))

    def test_missing_page_and_not_in_navigation(self):
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": REF_PAGE, "extra.mdx": "hi\n"})
        doc = schema({"/things/": self.THINGS["paths"]["/things/"], "/other/": {"post": op()}})
        got = codes(t.run(doc))
        self.assertIn(("MISSING_PAGE", "POST /other/"), got)
        self.assertIn(("NOT_IN_NAVIGATION", "extra"), got)

    def test_trailing_slash_and_param_name_do_not_matter(self):
        doc = schema({"/things/{thing_id}": {"get": op(params=[{"name": "thing_id", "in": "path"}])}})
        page = "```\nGET https://api.futuur.com/v2.0/things/{id}/\n```\n"
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": page})
        r = t.run(doc)
        self.assertEqual(codes(r), [])  # also: path param documented by the URL even though it is named {id} there

    def test_example_id_in_url_matches_the_template(self):
        doc = schema({"/things/{id}/": {"get": op()}})
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": "```\nGET /v2.0/things/123/\n```\n"})
        self.assertEqual(codes(t.run(doc)), [])

    def test_orphan_page_and_orphan_reference(self):
        pages = {
            "api-reference/gone.mdx": "```\nGET /v2.0/gone/\n```\n",
            "api-reference/mixed.mdx": "```\nGET /v2.0/things/\n```\n\n```\nGET /v2.0/ghost/\n```\n",
            "api-reference/blank.mdx": "nothing declared\n",
        }
        t = self.tree(list(p[:-4] for p in pages), pages)
        got = codes(t.run(schema({"/things/": {"get": op()}})))
        self.assertIn(("ORPHAN_PAGE", "api-reference/gone"), got)
        self.assertIn(("ORPHAN_PAGE", "api-reference/blank"), got)
        self.assertIn(("ORPHAN_ENDPOINT_REF", "api-reference/mixed"), got)

    def test_navigation_nested_duplicates_and_missing_files(self):
        nav = {"tabs": [
            {"tab": "A", "groups": [{"group": "g", "pages": ["a", {"group": "inner", "pages": ["sub/b.mdx", "/a"]}]}]},
            {"tab": "B", "pages": ["missing", "https://example.com", "GET /events", {"root": "c", "pages": []}]},
        ]}
        t = self.tree(nav, {"a.mdx": "x\n", "sub/b.mdx": "x\n", "c.mdx": "x\n"})
        got = codes(t.run(schema({"/x/": {"get": op()}})))
        self.assertIn(("DUPLICATE_NAV_ENTRY", "a"), got)
        self.assertIn(("NAV_ENTRY_NO_FILE", "missing"), got)
        self.assertNotIn(("NOT_IN_NAVIGATION", "sub/b"), got)  # nested group walked
        self.assertNotIn(("NOT_IN_NAVIGATION", "c"), got)  # "root" of a group
        self.assertFalse([c for c in got if c[0] == "NAV_ENTRY_NO_FILE" and c[1] != "missing"])

    def test_request_field_documented_for_the_neighbour_endpoint_is_reported(self):
        page = Sections.PAGE
        doc = schema({"/a/": {
            "get": op(params=[{"name": "shared_name", "in": "query"}]),
            "post": op(params=[{"name": "shared_name", "in": "query"}], body=obj("own_name")),
        }})
        t = self.tree(["api-reference/a"], {"api-reference/a.mdx": page})
        self.assertEqual(codes(t.run(doc)), [("MISSING_FIELD", "POST /a/ query:shared_name")])

    def test_no_body_page_does_not_need_body_fields(self):
        doc = schema({"/things/": {"post": op(body=obj("artifact"))}})
        page = "```\nPOST /v2.0/things/\n```\n\nThis endpoint does not accept a request body.\n"
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": page})
        self.assertEqual(codes(t.run(doc)), [])

    def test_reference_page_wins_over_guide(self):
        doc = schema({"/things/": {"get": op(params=[{"name": "limit", "in": "query"}])}})
        files = {
            "api-reference/t.mdx": "```\nGET /v2.0/things/\n```\n",
            "guides/g.mdx": "```\nGET /v2.0/things/?limit=5\n```\n",
        }
        t = self.tree(["api-reference/t", "guides/g"], files)
        self.assertEqual(codes(t.run(doc)), [("MISSING_FIELD", "GET /things/ query:limit")])

    def test_allow_list(self):
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": REF_PAGE, "x.mdx": "x\n"})
        doc = schema({"/things/": self.THINGS["paths"]["/things/"], "/hidden/{id}/": {"get": op()}})
        allow = {
            "endpoints": [{"endpoint": "GET /hidden/{other_name}", "reason": "internal"}],
            "fields": [{"endpoint": "GET /things/", "field": "missing_*", "kind": "response", "reason": "r"},
                       {"endpoint": "GET /things/", "field": "missing_q", "kind": "request", "reason": "q"}],
            "pages": [{"page": "x", "codes": ["NOT_IN_NAVIGATION"], "reason": "n/a"},
                      {"page": "never", "reason": "unused"}],
        }
        r = t.run(doc, allow)
        self.assertEqual(r["counts"]["issues_total"], 0)
        self.assertEqual(r["counts"]["ignored_total"], 4)
        self.assertEqual([e["page"] for e in r["unused_allow_list_entries"]], ["never"])

    def test_allow_list_requires_reason(self):
        with self.assertRaises(dc.CoverageError):
            dc.Allow({"endpoints": [{"endpoint": "GET /x/"}]}, "t")
        with self.assertRaises(dc.CoverageError):
            dc.Allow({"fields": [{"endpoint": "GET /x/", "reason": "r"}]}, "t")

    def test_mintignore_hides_drafts(self):
        t = self.tree(["a"], {"a.mdx": "x\n", "drafts/d.mdx": "x\n", "b.draft.mdx": "x\n"},
                      mintignore="# c\ndrafts/\n*.draft.mdx\n")
        got = codes(t.run(schema({"/x/": {"get": op()}})))
        self.assertFalse([c for c in got if c[0] == "NOT_IN_NAVIGATION"])

    def test_websocket_names(self):
        tag = {"name": "Websocket", "description": "## Channels\n| `chan-a` | x |\n| `chan-b` | y |\n\n"
                                                    "## Events at a glance\n| `evt.one` | z |\n"}
        t = self.tree(["api-reference/websocket/o"], {"api-reference/websocket/o.mdx": "Channel `chan-a` and evt.one.\n"})
        r = t.run(schema({"/x/": {"get": op()}}, tags=[tag]))
        self.assertEqual([c for c in codes(r) if c[0].startswith("MISSING_WS")], [("MISSING_WS_CHANNEL", "chan-b")])

    def test_output_is_deterministic(self):
        t = self.tree(["api-reference/t"], {"api-reference/t.mdx": REF_PAGE})
        a, b = t.run(self.THINGS), t.run(self.THINGS)
        self.assertEqual(dc.render_markdown(a, "src"), dc.render_markdown(b, "src"))
        self.assertEqual(json.dumps(a), json.dumps(b))


class SchemaShapes(unittest.TestCase):
    def fields(self, doc: dict, label: str) -> list[tuple[str, str]]:
        spec = dc.Spec(doc)
        return dc.schema_fields(spec, spec.operations()[label])

    def test_refs_allof_readonly_and_writeonly(self):
        doc = schema(
            {"/p/": {"post": op(body={"$ref": "#/components/schemas/In"}, response={"$ref": "#/components/schemas/Out"})}},
            components={"schemas": {
                "In": {"allOf": [{"$ref": "#/components/schemas/Base"}], "properties": {"b": {"type": "string"},
                       "ro": {"type": "string", "readOnly": True}}},
                "Base": obj("a"),
                "Out": {"type": "object", "properties": {
                    "id": {"type": "integer"}, "pw": {"type": "string", "writeOnly": True},
                    "wrapped_ro": {"allOf": [{"$ref": "#/components/schemas/Base"}], "readOnly": True}}},
            }})
        self.assertEqual(self.fields(doc, "POST /p/"),
                         [("body", "a"), ("body", "b"), ("response", "id"), ("response", "wrapped_ro")])

    def test_results_wrapper_with_and_without_pagination(self):
        rows = {"type": "array", "items": obj("row_a")}
        paged = {"type": "object", "properties": {"pagination": {"type": "object"}, "results": rows}}
        plain = {"type": "object", "properties": {"results": rows, "extra": {"type": "string"}}}
        doc = schema({"/a/": {"get": op(response=paged)}, "/b/": {"post": op(response=plain)}})
        self.assertEqual(self.fields(doc, "GET /a/"), [("response", "pagination"), ("response", "results"), ("response", "row_a")])
        self.assertEqual(self.fields(doc, "POST /b/"), [("response", "results"), ("response", "extra"), ("response", "row_a")])

    def test_list_response_and_list_body_use_item_fields(self):
        doc = schema({"/a/": {"post": op(body={"type": "array", "items": obj("o")},
                                         response={"type": "array", "items": obj("r")})}})
        self.assertEqual(self.fields(doc, "POST /a/"), [("body", "o"), ("response", "r")])

    def test_path_level_parameters_are_inherited_and_overridable(self):
        doc = schema({"/a/{id}/": {
            "parameters": [{"name": "id", "in": "path"}, {"name": "q", "in": "query", "description": "shared"}],
            "get": op(params=[{"name": "q", "in": "query"}]),
        }})
        spec = dc.Spec(doc)
        params = spec.operations()["GET /a/{id}/"]["params"]
        self.assertEqual([(p["in"], p["name"]) for p in params], [("path", "id"), ("query", "q")])
        self.assertNotIn("description", params[1])

    def test_ref_cycles_and_junk_do_not_crash(self):
        doc = schema({"/a/": {"get": op(response={"$ref": "#/components/schemas/Loop"}),
                              "post": {"responses": "oops", "requestBody": "junk", "parameters": "junk"}}},
                     components={"schemas": {"Loop": {"allOf": [{"$ref": "#/components/schemas/Loop"}], "properties": {"x": {}}},
                                             "Bad": {"properties": ["not", "a", "dict"]}}})
        self.assertEqual(self.fields(doc, "GET /a/"), [("response", "x")])
        self.assertEqual(self.fields(doc, "POST /a/"), [])

    def test_bad_documents_are_rejected(self):
        for raw in (b"not json", b"[]", b'{"paths": []}', b"openapi: 3.0.0\npaths: {}\n"):
            with self.assertRaises(dc.CoverageError):
                dc.parse_schema_bytes(raw, "t")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "docs.json").write_text('{"navigation": []}', encoding="utf-8")
            with self.assertRaises(dc.CoverageError):  # no operations: must not read as "all documented"
                dc.analyse(schema({}), Path(tmp), dc.Allow({}, "t"))

    def test_bom_is_accepted(self):
        raw = b"\xef\xbb\xbf" + json.dumps(schema({"/a/": {"get": op()}})).encode()
        self.assertIn("/a/", dc.parse_schema_bytes(raw, "t")["paths"])

    def test_non_http_urls_are_refused(self):
        with self.assertRaises(dc.CoverageError):
            dc.fetch_schema("file:///etc/passwd", 1)


class Cli(unittest.TestCase):
    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dc.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tree = Tree(["api-reference/t"], {"api-reference/t.mdx": REF_PAGE})
            try:
                sf = tmp_path / "schema.json"
                sf.write_text(json.dumps(Analyse.THINGS), encoding="utf-8")
                base = ["--schema-file", str(sf), "--repo-root", str(tree.root), "--ignore", str(tmp_path / "none.json")]
                code, _, err = self.run_main(*base)
                self.assertEqual(code, 2)  # explicit --ignore that does not exist
                (tmp_path / "ignore.json").write_text("{}", encoding="utf-8")
                base[-1] = str(tmp_path / "ignore.json")
                code, out, _ = self.run_main(*base, "--json", str(tmp_path / "sub" / "o.json"), "--markdown", str(tmp_path / "o.md"))
                self.assertEqual(code, 1)
                self.assertIn("MISSING_FIELD", out)
                report = json.loads((tmp_path / "sub" / "o.json").read_text(encoding="utf-8"))
                self.assertEqual(report["counts"]["issues_total"], 2)
                self.assertIn("### Parameters and fields", (tmp_path / "o.md").read_text(encoding="utf-8"))
                code, _, _ = self.run_main(*base, "--report-only")
                self.assertEqual(code, 0)
                sf.write_text("{ broken", encoding="utf-8")
                code, _, err = self.run_main(*base)
                self.assertEqual(code, 2)
                self.assertIn("not valid JSON", err)
            finally:
                tree.close()

    def test_markdown_values_cannot_break_out_of_code(self):
        self.assertEqual(dc.md_code("a`b\nc"), "`a'b c`")


if __name__ == "__main__":
    unittest.main(verbosity=1)
