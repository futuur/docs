---
name: sync-futuur-api-docs
description: Aligns this Mintlify docs repo with the live Futuur Django API OpenAPI schema. Downloads the schema, diffs endpoints and fields against local MDX pages, adds missing API reference pages, and updates docs.json. Use when the user invokes this skill, after Django/API changes, or when asked to sync, align, or match docs with the Futuur API. Supports an optional environment argument (production, local).
metadata:
  default-environment: production
---

# Sync Futuur API docs

Keep **Mintlify MDX** in this repo aligned with the **live Django API** spec. The API is the source of truth; this repo documents it.

## Environment argument

When invoked as `/sync-futuur-api-docs <environment>`, read `<environment>` from the user's message (text after the skill name). If omitted, use **`production`**.

| Environment | Base URL | Schema URL | Interactive docs |
|-------------|----------|------------|------------------|
| `production` (default) | `https://api.futuur.com` | `https://api.futuur.com/docs/schema/` | `https://api.futuur.com/docs/` |
| `staging` | `https://api-staging.futuur.com` | `https://api-staging.futuur.com/docs/schema/` | `https://api-staging.futuur.com/docs/` |
| `local` | `http://127.0.0.1:8000` | `http://127.0.0.1:8000/docs/schema/` | `http://127.0.0.1:8000/docs/` |

Use the selected environment for **all** fetch, diff, and verify steps in this workflow. Pass `--env <environment>` to the compare script.

To add another environment (e.g. staging), extend `ENVIRONMENTS` in [scripts/compare_openapi.py](scripts/compare_openapi.py) and update this table.

**Examples**

- `/sync-futuur-api-docs` → production
- `/sync-futuur-api-docs production` → production
- `/sync-futuur-api-docs local` → local Django dev server

| Source of truth | URL / file |
|-----------------|------------|
| Live OpenAPI (Django) | `<schema URL for selected environment>` |
| Interactive docs | `<docs URL for selected environment>` |
| Mintlify pages | `api-reference/**/*.mdx`, `concepts/`, `guides/` |
| Navigation | `docs.json` |

## Workflow

Copy this checklist and track progress:

```
- [ ] 0. Resolve environment from invocation (default: production)
- [ ] 1. Fetch live schema
- [ ] 2. Diff live vs local JSON
- [ ] 3. Diff live vs Mintlify (REST pages + nav + Websocket tag)
- [ ] 4. Report gaps to user (brief)
- [ ] 5. Apply fixes
- [ ] 6. Update CHANGELOG.md
- [ ] 7. Verify (compare script + mint broken-links if available)
```

### Step 0 — Resolve environment

Parse the environment from the slash invocation or user message. Default to `production` when not specified.

### Step 1 — Fetch live schema

Replace `<SCHEMA_URL>` with the schema URL for the selected environment (see table above).

```bash
curl -sS "<SCHEMA_URL>" -o "Futuur API Documentation (v2.0).json"
```

Use UTF-8 when reading the JSON in scripts.

### Step 2 — Diff schemas

Run the compare script with the same environment:

```bash
python .cursor/skills/sync-futuur-api-docs/scripts/compare_openapi.py --env <environment>
```

Report:

- Endpoints in **live only** (need new MDX + `docs.json` entry)
- Endpoints **removed** from live (deprecate or remove pages)
- **Parameter** diffs on shared endpoints
- **Schema** adds/removes/renames (`EventDetail`, `UserPrivate`, paginated wrappers, etc.)
- **Websocket tag** changes in `tags[]` (channels, events, payloads, auth — see below)

### Step 3 — Diff Mintlify coverage

1. List every `paths` operation in the live schema (`GET`, `POST`, `PATCH`, …).
2. Map each to an MDX page using [reference.md](reference.md).
3. Confirm every mapped page is listed under **API Reference** in `docs.json`.
4. Spot-check **concepts** and **guides** for stale field names (see reference).
5. Read the **`Websocket` OpenAPI tag** (`tags[]` where `name === "Websocket"`). This is the source of truth for Pusher realtime docs — it is **not** in `paths`. Diff its markdown `description` against Mintlify websocket/realtime pages (currently none in nav — create if missing).

### Websocket (Pusher realtime)

Futuur delivers realtime updates over **Pusher WebSockets**. The full spec lives in the OpenAPI **`Websocket` tag** description (long markdown in `tags[].description`), not as REST path entries.

When syncing, extract that tag from the fetched schema and align Mintlify pages to it. Use the selected environment's base URL for auth examples (e.g. `https://api.futuur.com/v2.0/pusher/auth/` or `http://127.0.0.1:8000/v2.0/pusher/auth/`).

#### Channel catalog

| Channel | Type | Auth | Purpose |
|---------|------|------|---------|
| `event` | public | none | Global feed: prices, volumes, new markets, comments, live data, status |
| `event-{event_id}` | public | none | Per-event BBO, order-book, and status updates |
| `private-user-{user_id}` | private | `POST /v2.0/pusher/auth/` | Per-user balance, deposits, orders, positions |
| `test-channel` | public | none | Connectivity testing (`test-event`) |

#### Event catalog

| Event | Channel | Emitted when |
|-------|---------|--------------|
| `best-prices-change` | `event`, `event-{event_id}` | A wagerable market's best bid/ask changes |
| `price-change` | `event` | An event's price/volume state changes |
| `new-market` | `event` | A new market is added to an event |
| `live-data-update` | `event` | Live data / status / resolution changes |
| `market-status-change` | `event`, `event-{event_id}` | Tradability fields change (status, bet window, disabled) |
| `market-comment` | `event` | A user posts a comment (~5s delay for replica lag) |
| `order-book-update` | `event-{event_id}` | Absolute top-N bid/ask levels for a changed market |
| `balance-changed` | `private-user-{user_id}` | User balance changed (no amount — refetch balances) |
| `deposit-success` | `private-user-{user_id}` | Deposit completed |
| `order-update` | `private-user-{user_id}` | Order create/open ack or status transition (fill/cancel/expire) |
| `position-update` | `private-user-{user_id}` | User wager shares changed |

Also see `WS-CHANGELOG.md` in the repo root for the current realtime contract (including breaking `order-book-update` changes).

#### Private channel authorization

Bots authorize with HMAC on `POST /v2.0/pusher/auth/` (`POST /v2.0/pusher/user-auth/` also exists):

- Body: `socket_id`, `channel_name`
- Sign (alphabetically sorted): `Key`, `Timestamp`, `channel_name`, `socket_id`
- A user may only subscribe to their own `private-user-{user_id}` channel

Copy Pusher client setup from the tag (JS client `8.4.0`, `cluster: "us2"`, app key from schema examples). Do not invent keys — take them from the live tag at sync time.

#### Key payload shapes to match

- **`best-prices-change`**: `market_id`, `event_id`, `currency_mode`, `best_ask`, `best_bid`, `spread` (also on `event-{event_id}`)
- **`price-change`**: event summary + `markets[]` with `price` object keyed by currency (`OOM`, `USDC`, …)
- **`order-book-update`** (per-event): `market_id`, `event_id`, `currency`, `currency_mode`, `top_n`, `ask[]`, `bid[]`, `timestamp` — top-N per market (not a refetch ping; not `order-book-delta`)
- **`order-update`** (private): create/open acks (`pending`/`open`) plus fill/cancel/expire — `order_id`, `market_id`, `event_id`, `status`, fill fields, optional `cancel_reason` / `expired_at`
- **`position-update`** (private): `market_id`, `event_id`, `position`, `currency`, `shares`, `purchases_amount`, `avg_price`
- **`order-book-snapshot`**: not emitted; full depth via REST only

#### Stale websocket patterns

| Wrong (old schema / docs) | Correct (current contract) |
|---------------------------|--------------------------------|
| Global feed on `market` channel | Global feed on `event` channel |
| Refetch ping `{ endpoint, question, currency }` or `order-book-delta` | Top-N `order-book-update` payload; full depth via REST |
| Full-depth `order-book-snapshot` streaming | Not emitted |
| `new-comment` / `balance-change` | `market-comment` / `balance-changed` |
| `best-prices-change` only on `event` | Also mirrored on `event-{event_id}` |
| `order-update` only fill/cancel/expire | Also create/open acks (`pending`/`open`) |

#### Mintlify pages to create or update

There is currently **no** websocket page in `docs.json`. When the tag differs from Mintlify (or pages are missing):

1. Keep `api-reference/websocket/` pages in sync: `overview.mdx` (setup), `authorization.mdx` (private channel HMAC auth), and `channels-and-events.mdx` (channel/event catalog and payloads) — copy tables from the tag.
2. Ensure the **Realtime (websockets)** group exists in `docs.json` under **API Reference**.
3. Cross-link from `introduction.mdx`, `guides/reading-the-order-book.mdx`, and order/wager guides where clients should subscribe after placing orders.

Mirror the OpenAPI tag structure: client setup → channel authorization → public `event` events → per-event channel → private user channel.

### Step 4 — Report

Give a short alignment summary (include the environment used):

- ✅ Aligned
- ❌ Missing pages / nav entries
- ⚠️ Stale fields (wrong names, old pagination shape, wrong auth)
- ⚠️ Websocket tag drift (channels, events, payloads, auth endpoints)

Do not commit unless the user asks.

### Step 5 — Apply fixes

**New endpoint**

1. Add `api-reference/<group>/<slug>.mdx` following existing pages (frontmatter, Endpoint, Authentication, Parameters, Response, Example).
2. Add the page path to `docs.json` in the correct group.
3. Cross-link from related pages (`introduction.mdx`, concepts, guides) when relevant.

**Updated endpoint**

- Match **HTTP method** and path exactly (e.g. cancel order is `PATCH /orders/{id}/cancel/`).
- Match **query/body** params to OpenAPI.
- Match **response** shape to `$ref` schemas — do not invent fields.

**Pagination** — list endpoints use this envelope (not top-level `count` / `next` / `previous`):

```json
{
  "pagination": { "total", "next", "previous", "page_size", "offset" },
  "results": []
}
```

Applies to: `GET /events/`, `GET /orders/`, `GET /wagers/`.

**Events** — prefer live schema names:

- `status`: `open` | `stopped` | `resolved` | `cancelled` | `paused` | `reversed`
- `resolution_mode`: `exclusive` | `non_exclusive` (not `markets_correlation` / linked vs independent)
- Dates: `bet_end_date`, `resolve_date` (not `closes_at` / `created_at` on event objects)
- `category` is an **array** of objects, not a single integer

**Account** — `UserPrivate` uses `wallet` (dict) and `email_confirmed`; balances also on `GET /me/balances/`. Ranking is `{ "ranking": "..." }` only.

**Auth** — copy `security` from OpenAPI per endpoint. These are **public** (no HMAC): `price_history`, `related_events`, `get_tax`, `markets/{id}/book`.

**Websocket / Pusher**

- Prefer `WS-CHANGELOG.md` and Mintlify websocket pages when the OpenAPI `Websocket` tag lags; otherwise copy channel/event/payload tables from the tag.
- Use environment-specific auth URLs (`<base_url>/v2.0/pusher/auth/`).
- Document `order-book-update` on `event-{event_id}` as top-N bid/ask levels per market (not a refetch ping; `order-book-delta` is removed). Full depth via REST only.
- Include HMAC signing example for API bots (Node or Python from the tag).

**MDX style** — follow `AGENTS.md`: second person, sentence-case headings, `<ParamField>` / `<ResponseField>`.

**API URLs** — use literal `https://api.futuur.com/v2.0` in request examples (canonical values live in `snippets/constants.mdx`). Do not use `{apiUrl}` / snippet imports for interpolation — Mintlify does not expand imported consts inside page code fences. In endpoint path templates, write `{id}` inside fenced code blocks only.

### Step 5b — Check values the admin can change

The schema and the backend code only show defaults for settings that Futuur changes from the admin: the order creation rate limit, the wallet challenge rate limit, the taker fee rate, the maker reward rate, and similar.

For every such number on a page you touch:

1. Read the live production value. Ask Futurino in Slack or query the database MCP, whichever is reachable.
2. If the live value differs from the page, fix the page.
3. If you cannot read the live value, remove the number. Describe the limit or rate in words and point to the response that reports it.
4. List in your report the values you confirmed and the ones you could not.

See "Values the admin can change" in `AGENTS.md`.

### Step 6 — CHANGELOG

Add a dated section at the top of `CHANGELOG.md` (new pages, nav, schema fixes). Mirror the 2026-05-29 entry style. Note the environment if not production.

### Step 7 — Verify

```bash
python .cursor/skills/sync-futuur-api-docs/scripts/compare_openapi.py --env <environment>
mint broken-links
```

Fix any real mismatches the script reports; ignore Mintlify false positives on internal `/api-reference/...` links if the dev server is not running.

## When the user says “I changed the API”

Ask which area changed if unclear (events, orders, wagers, account, **websocket/realtime**). If they are testing locally, suggest `/sync-futuur-api-docs local`. Then run the full workflow focused on that tag/path prefix.

## Additional resources

- Endpoint → MDX map and stale-field checklist: [reference.md](reference.md)
- Environment URLs and `--env` flag: [scripts/compare_openapi.py](scripts/compare_openapi.py)
