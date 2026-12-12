# Scripts

## `docs_coverage.py`: detect docs drift

Compares the public OpenAPI schema with the docs, so a new endpoint, parameter or response field cannot go undocumented without somebody noticing. Python 3.11, standard library only. It only reads: one `GET` of the public schema, plus local files.

```bash
python scripts/docs_coverage.py                       # live schema, exit 1 on drift
python scripts/docs_coverage.py --report-only         # same report, always exit 0
python scripts/docs_coverage.py --schema-file schema.json   # offline run against a saved copy
python scripts/docs_coverage.py --json out.json --markdown out.md
python scripts/test_docs_coverage.py                  # self-test: matching rules on tiny in-memory fixtures, no network
```

| Option | Default | Purpose |
| --- | --- | --- |
| `--schema-url` | `https://api.futuur.com/docs/schema/` | Schema to fetch (GET only, three tries; a 4xx answer other than 408 and 429 is not retried). |
| `--schema-file` | none | Read the schema from a local JSON file instead. |
| `--repo-root` | the folder above `scripts/` | Docs repository to scan. |
| `--ignore` | `scripts/docs_coverage_ignore.json` | Allow-list file. |
| `--json` | none | Write the machine-readable report. |
| `--markdown` | none | Write a markdown summary (used for the issue and the run page). |
| `--report-only` | off | Exit 0 even when drift is found. |
| `--timeout` | 30 | Network timeout in seconds. |

Exit codes: `0` no drift (or `--report-only`), `1` drift found, `2` the check could not run (schema fetch or parse failure, a schema with no operations, a bad allow-list, an unwritable output file, or a crash). A schema that has no operations is refused, never reported as "all documented".

The endpoint serves JSON (`application/vnd.oai.openapi+json`). A YAML file is rejected with a clear message.

### What it checks

| Code | Meaning |
| --- | --- |
| `MISSING_PAGE` | A path and method in the schema that no page documents. |
| `NOT_IN_NAVIGATION` | A `.mdx` page that `docs.json` does not list. |
| `MISSING_FIELD` | A request parameter, request body field or top-level response field in the schema that is not mentioned on the page that documents the endpoint. |
| `ORPHAN_PAGE` | An `api-reference/` page whose endpoint is not in the schema (or that declares no endpoint). |
| `ORPHAN_ENDPOINT_REF` | A page documents one endpoint the schema does not have, next to endpoints it does have. |
| `DUPLICATE_NAV_ENTRY` | The same page listed more than once in `docs.json`. |
| `NAV_ENTRY_NO_FILE` | `docs.json` lists a page with no file. |
| `MISSING_WS_CHANNEL`, `MISSING_WS_EVENT` | A channel or event in the schema's `Websocket` tag that no `api-reference/websocket/` page mentions. |

### How a page is matched to an endpoint

A page documents `METHOD /path` when it has any of these (the `/v2.0` prefix, host, query string, trailing slash and `{param}` names are ignored when comparing; `:id` and `<id>` count as `{id}`, and a literal example such as `/events/123/` or `/me/0xabc/` matches the one schema endpoint with a `{param}` in that place):

- A frontmatter `api:` or `openapi:` line, for example `api: "POST /orders/"`.
- A code fence whose first line is `METHOD URL`, for example `GET https://api.futuur.com/v2.0/events/`. This is the `## Endpoint` block on reference pages.
- A heading that contains the endpoint in inline code.
- A table row on an `api-reference/` page whose first cell has the endpoint in inline code (used by `me/safe.mdx`).

A passing mention in prose does not count, and neither does a call to a host other than `futuur.com` or localhost. When an `api-reference/` page and a guide both document an endpoint, fields are checked against the reference page only. Pages hidden by `.mintignore` (for example `drafts/`, `*.draft.mdx`) are not scanned.

### How a field counts as documented

A schema name counts as mentioned when it appears on the page as a `<ParamField>` or `<ResponseField>` attribute, in inline code, as a table cell, as a JSON key, as a query-string key, or as a cURL header. The attribute has to fit the field: `<ParamField query="market">` documents a query parameter called `market`, not a response field of that name; `<ResponseField name="x">` documents response fields only. Header names ignore case. Plain prose words do not count. A page that says it "does not accept a request body" is not asked to document body fields that the schema lists.

A path parameter also counts when the URL on the page has a placeholder in that position, whatever the page calls it (`/me/session-delegations/{id}/` documents the schema's `{delegation_id}`).

When one page documents several endpoints, each request field (parameter or body field) has to be mentioned in that endpoint's own section, meaning the heading section that holds its endpoint line. Text in a neighbour's section does not count; text outside every endpoint section, such as an intro, counts for all of them, and a section that says "the same body as above" is checked against the whole page. Response fields count anywhere on the page, because one response object is often described once and shared.

Fields are counted per endpoint. `readOnly` schema properties are not request fields, `writeOnly` ones are not response fields, a body or response that is a list is read through its item schema, and when a response has a `results` list both the wrapper (`pagination`, `results`, ...) and the row fields are expected. The first 2xx response is the one checked.

### Coverage numbers

`--json` writes `coverage.endpoints` (documented / total, and how many are reachable from `docs.json`), `coverage.fields` (documented / total, plus the share on pages that exist), `coverage.websocket`, `counts` per issue code, every `issues` item, every allow-listed item under `ignored`, and the per-endpoint detail under `endpoints`.

### What it cannot see

The schema is the only source of truth, so drift outside it is invisible:

- Websocket payload fields. Only the channel and event names in the `Websocket` tag are checked, not the shape of each message.
- Error codes, error response bodies and their messages. The schema does not list them.
- Rate limits and throttling values, including limits that staff can change.
- Behaviour: what an endpoint does, validation rules, enum meanings, defaults and limits that are only in code.
- Endpoints and fields that are live but missing from the public schema, such as staff-only or not-yet-published routes.
- Whether a mention is correct. A field in a table with the wrong type or description still counts as documented, and so does a name in inline code that only says the field is ignored.
- Which nested object a name belongs to. A `<ResponseField>` for a nested key counts for a top-level field of the same name.
- Whether the page that a section points at ("as in List wagers") says anything. Fields a page leaves to another page are reported on the page that is checked.
- Parameters that the schema generator adds to every route, such as `ordering` on a `POST`. They are reported like any other; allow-list them if they are not real.
- Fields below the top level of a response (nested objects and array elements), and request body fields beyond the first level.
- Links, images, MDX syntax and terminology. Use `mint broken-links` for links.

### Allow-list: `docs_coverage_ignore.json`

For gaps that are deliberate. Every entry needs a `reason`. The file starts empty:

```json
{
  "endpoints": [],
  "fields": [],
  "pages": [],
  "websocket": []
}
```

Entries use shell-style wildcards (`*`). Endpoints are written as `METHOD /path/` without `/v2.0`. JSON has no comments, so here is one example of each section (do not copy it unless it is true):

```json
{
  "endpoints": [
    { "endpoint": "GET /me/avatar/", "reason": "Cosmetic profile endpoint, intentionally not documented." }
  ],
  "fields": [
    { "endpoint": "GET /events/", "field": "hot", "kind": "response", "reason": "Internal ranking hint, not a supported field." }
  ],
  "pages": [
    { "page": "index", "codes": ["NOT_IN_NAVIGATION"], "reason": "Home page, reached from the site root." }
  ],
  "websocket": [
    { "name": "test-channel", "reason": "Connectivity test only." }
  ]
}
```

- `endpoints`: no page needed, and its fields are not reported. On an endpoint that has a page, it also silences that page's `MISSING_FIELD` items. Like page matching, it ignores a trailing slash and the names inside `{braces}`: `GET /events/{event_id}` matches `GET /events/{id}/`. A `*` matches any run of characters.
- `fields`: `endpoint` and `field` are patterns. `kind` is optional: `response`, `body`, `query`, `path`, `header`, or `request` for any of the request kinds.
- `pages`: `page` is a path without `.mdx`. `codes` is optional and limits the entry to those issue codes (`NOT_IN_NAVIGATION`, `ORPHAN_PAGE`, `ORPHAN_ENDPOINT_REF`, `DUPLICATE_NAV_ENTRY`, `NAV_ENTRY_NO_FILE`).
- `websocket`: a channel or event name.

An entry that matches nothing is listed as unused so the file does not collect dead rows. That does not fail the check.

### Workflow: `.github/workflows/docs-coverage.yml`

| Trigger | What happens |
| --- | --- |
| Pull request that touches `.mdx`, `docs.json`, `.mintignore`, the scripts or the allow-list | `check` job runs the self-test, then the script. The PR fails on any drift the allow-list does not cover. The summary is added to the run page. A newer push cancels the run in progress. |
| Mondays 06:17 UTC | `drift-issue` job runs with `--report-only`. With drift, it opens or updates the one open issue titled `Docs coverage drift`. With no drift and an open issue, it comments and closes it. A failed run (exit `2`) never closes or edits the issue. |
| Manual dispatch | Runs `check`. Tick `open_issue` to also run the issue job. |

The workflow uses only `actions/checkout`, `actions/setup-python` and `actions/github-script`, pinned by major version. It grants `contents: read`, plus `issues: write` on the issue job only, uses the built-in `GITHUB_TOKEN` and no secrets, and passes no untrusted text to a shell. Schema-derived text reaches the issue body only through a file, inside inline code. Pull requests from forks run with the read-only token that GitHub gives them; the workflow uses `pull_request`, never `pull_request_target`.

The issue is found by its exact title, its author (`github-actions[bot]`) and a hidden marker line in the body, so an issue a person opened with the same title is left alone. Two runs cannot race (one `concurrency` group). The body holds no run link or date, so it is rewritten only when the drift list changes; the report lists are sorted, so the order does not move between runs. The body is cut at 60,000 characters, under the 65,536 limit of GitHub.

Notes:

- The PR check reads the live schema. If the API changes, every PR that touches docs fails until the docs catch up or the allow-list covers the gap. If you make the check required, remove the `paths:` filter from the workflow so the required check always reports.
- A network failure fails the run with exit code `2`. Re-run it.

## `inline-api-constants.py`

Replaces `{apiUrl}` style template tags in MDX with the literal values from `snippets/constants.mdx`, so examples are copy-pasteable. Run `python scripts/inline-api-constants.py` from the repo root.

## `signed_orders/`: prove the signing examples

The code blocks of `guides/move-bot-to-signed-orders.mdx` are the files in `scripts/signed_orders/`. `test_signed_orders.py` runs them, unmodified, against a local stand-in for the API that checks each signature with the backend's own `verify_intent_signature` (imported from a `futuur/core` checkout, no database and no settings file). It also checks the hash vector the guide publishes and that the guide's code blocks still equal the tested files. Every key is generated in the test.

```bash
pip install requests eth-account==0.13.6 web3==7.14.0 django      # the backend's pins
(mkdir js && cd js && npm init -y && npm install viem ethers)
(cd scripts/signed_orders/rust && cargo build --release)       # optional
python scripts/signed_orders/test_signed_orders.py --core-path ../core --js-dir js --rust-bin scripts/signed_orders/rust/target/release/futuur_intent
```

Without `--js-dir` or `--rust-bin` the JavaScript or Rust checks are skipped and reported as skipped. The stand-in re-implements the HMAC check, the nonce counter and `maxUsdcRaw`; the module docstring lists what is real and what is not. Run it again after any change to the guide's code or to `finance/settlement/order_auth.py`.
