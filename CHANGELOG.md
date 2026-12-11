# Changelog

## 2026-12-11 — Production accuracy pass

Checked every page against the production backend code and made the pages agree with each other, on top of the entries below. On-chain trading, wallet derive, session keys, and the Safe endpoints stay Coming soon and keep the wording of the earlier entries: no test-host details.

### Added

- New pages: `quickstart.mdx`, `concepts/fees.mdx`, `concepts/resolution.mdx`, `coming-soon.mdx`, `guides/pagination-and-filtering.mdx`, `guides/market-making.mdx`, `api-reference/orders/fills.mdx`, `api-reference/events/chart.mdx`, `api-reference/events/news-events.mdx`.
- `errors.mdx` — a table of `POST /realtime/auth/` errors, `OrderBookNoMatchingOrders`, `database_conflict`, `deprecated_api_version`, the `offset` limit, four wallet-derive codes, and (Coming soon) `conversion_required`, `account_excluded_from_onchain`, and `paymaster_busy`.
- `rate-limits.mdx` — `POST /realtime/auth/` (30 per minute) and the `429` response body.
- `environment.mdx` — `GET /orders/{id}/fills/` listed as live.
- `api-reference/orders/create.mdx` and related pages — `post_only`.
- Cross-links to the new pages from the home page, the introduction, the order and wager concepts, and the list endpoints.

### Fixed

- Response shapes: lists return `{pagination, results}`, decimals are JSON numbers, a market has `title`, and `price` is an object keyed by currency.
- Pagination: a `limit` above 500 is capped at 500 without an error. Only an `offset` above 10,000 returns `400`.
- `authentication.mdx` — the 300-second `Timestamp` window is not enforced on production yet (Coming soon). Without credentials, order writes return `403 UserUnconfirmedEmail` and `GET /orders/` returns `200` with an empty list. The failed-authentication block lasts 60 seconds and returns `Retry-After: 60`.
- `rate-limits.mdx` — a batch counts as one request against the 30-per-minute create limit. The three cancel endpoints share one 2,000-per-minute bucket. Retrying a `POST` is described through `Idempotency-Key` (successful responses are kept for 24 hours); the 1-second `wager_action_duplicated` rule does not apply to order endpoints and was removed.
- `errors.mdx` — match on `code`, not on `type`. `MakerOnlyOrder` covers `post_only`. `OrderBookConflictingOrders` covers bids. After `IOCUnavailable` the order may have been saved. Not every on-chain error is a `400`. `POST /realtime/auth/` and `POST /pusher/auth/` answer `401` and `429` in the standard format.
- `guides/get-api-keys.mdx` — wallet derive (Coming soon) documents the version 2 `DeriveApiKey` message with `site`.
- `guides/mcp.mdx` — `-e` options go before `--` in the `claude mcp add` command; local scope and the `.mcp.json` project config path.
- Event and market terminology, and sentence-case headings, across the pages.

### Changed

- Removed the duplicate `api-reference/events/tax.mdx`. `api-reference/events/get-tax.mdx` is the page for that endpoint.
- `README.md` — replaced the Mintlify starter text with a README for this repository.

## 2026-11-19 — API trading keys (coming soon)

Documented API trading keys: a session key made for a bot. Users who cannot export their wallet key (email or Magic login), or who do not want the owner key on a server, sign one delegation and run a bot with the trading key. They are coming soon and are not on `https://api.futuur.com`, so they are documented in the existing session key pages and not in API Reference.

### Added

- `concepts/session-keys.mdx` — API trading keys section: `purpose: "api"`, who holds the key, 180-day default lifetime, up to 5 live keys per Safe counted apart from browser sessions, and never evicted by browser sessions.
- `guides/session-keys.mdx` — `purpose` and `label` on prepare and create, `GET /me/session-delegations/` to list live keys, revoking an API trading key, and the new `purpose`, `label`, and `created_at` response fields.
- `guides/get-api-keys.mdx`, `concepts/on-chain-trading.mdx` — "Trade from a bot without your wallet key" path.
- `errors.mdx` — `api_trading_key_limit`, `session_purpose_invalid`, and `session_label_invalid`.

## 2026-11-18 — WebSocket gateway, Pusher deprecated

The realtime docs now lead with Futuur's WebSocket gateway at `wss://realtime.futuur.com/v1`. Pusher is deprecated and keeps working until 2027-03-18, after which only the gateway delivers realtime data to API users.

### Changed

- `api-reference/websocket/overview.mdx` — the gateway: connect, frames, message envelope, snapshot, `since`, `reset`, gaps, errors, close codes, limits, Python and JavaScript examples, and a "Migrating from Pusher" section. Pusher client setup is kept as deprecated.
- `api-reference/websocket/authorization.mdx` — private channel tokens from `POST /realtime/auth/` with HMAC signing (Python and Node.js), a private channel example, and the Pusher authorization marked deprecated.
- `api-reference/websocket/channels-and-events.mdx` — `price-change`, `new-market`, `live-data-update`, and `new-comment` are also published on `event-{event_id}`. Pusher-only snippets removed.
- `errors.mdx`, `introduction.mdx`, `guides/reading-the-order-book.mdx` — point at the gateway.
- `snippets/constants.mdx` — adds `realtimeUrl` and `realtimeAuthUrl`.
- `WS-CHANGELOG.md` — gateway and deprecation entry.

## 2026-11-18 — Session keys (coming soon)

Documented session keys: the Safe owner signs one delegation, then a throwaway key signs Web3 orders. They are coming soon and are not on `https://api.futuur.com`, so the endpoints are documented in a guide and not in API Reference. Both new pages are tagged Coming soon.

### Added

- `concepts/session-keys.mdx` — what a session key is, what it can and cannot do, lifetime, limits (per-order cap, rolling budget, price guard), revoking, security notes, and how the website uses it. Tagged Coming soon.
- `guides/session-keys.mdx` — `POST /me/session-delegations/prepare/`, `POST /me/session-delegations/`, `GET /me/session-delegations/active/`, `DELETE /me/session-delegations/{id}/`, signing orders with the session key, and a Python example. Tagged Coming soon.
- `errors.mdx` — Session key errors: the five `session_*` order codes and the codes returned while creating a session.

### Changed

- `concepts/on-chain-trading.mdx`, `guides/on-chain-first-order.mdx` — link to the session key pages.
- `docs.json`: On-chain trading group includes `concepts/session-keys` and `guides/session-keys`.
- `AGENTS.md` — session keys are no longer listed under Polymarket-only products we do not have.

## 2026-11-03 — Phase-one accuracy pass

Brought the docs in line with production, and the coming-soon on-chain pages in line with the phase-one build. On-chain trading stays tagged Coming soon.

### Fixed

- `authentication.mdx` — the Python example used `datetime.utcnow().timestamp()`, which reads naive UTC as local time and sends a timestamp off by the machine's UTC offset. It now uses `int(time.time())`.

### Changed

- `concepts/on-chain-trading.mdx` (Coming soon) — matching is best price first, user or AMM. A resting user order wins only at an equal price. The old text said user orders always matched first.
- `guides/on-chain-first-order.mdx` (Coming soon) — common errors include an ask larger than the position (on-chain shares settle in 0.01 steps).

### Added

- `api-reference/orders/create.mdx` — `time_in_force` (`gtc` default, `ioc`). It is live on production and was undocumented.

## 2026-10-27 — Inventory merge (coming soon)

Documented the phase-one complete-set merge so API callers can prepare. It is not on `https://api.futuur.com` yet, so it is a guide rather than an API Reference page. Overlapping long and short shares on one market return collateral at $1 a set. Split-before-quoting is documented only and is not implemented.

### Added

- `guides/merge-complete-set.mdx` — `GET` and `POST /v2.0/inventory-merges/`, who may call, and the error codes. A resolved market is redeemed, not merged. Tagged Coming soon.
- `guides/split-before-quoting.mdx` — split collateral into a YES+NO set before quoting. Tagged Coming soon. Phase one covers the merge half only.

### Changed

- `concepts/on-chain-trading.mdx` — “Not in this release” links the merge and split guides.
- `docs.json`: Guides includes both pages. No API Reference entry, because the endpoint is not in the production schema.

## 2026-09-18 — Conditional tokens (coming soon)

Documented the coming-soon ERC-1155 outcome-token model (binary CTF and exclusive N≥3). Production remains HMAC-only ledger settlement. No unpublished endpoints were added to API Reference.

### Added

- `concepts/conditional-tokens.mdx` — two rails (binary vs exclusive N≥3), Yes/No ERC-1155, convert, match shapes, resolution. Tagged Coming soon.

### Changed

- `concepts/on-chain-trading.mdx` — complementary both-buy is per-condition; settlement table distinguishes first-cutover collateral from later outcome tokens; “Not in this release” now points at conditional tokens instead of saying positions stay in the DB forever
- `concepts/orders.mdx`, `guides/on-chain-first-order.mdx`, `introduction.mdx` — links to conditional tokens
- `docs.json`: On-chain trading group includes `concepts/conditional-tokens`

## 2026-09-08 — On-chain trading (coming soon)

Documented the coming-soon CLOB / on-chain builder flow. Production remains HMAC-only ledger settlement. No unpublished endpoints were added to API Reference.

### Added

- `guides/get-api-keys.mdx` — two credentials (HMAC pair vs owner EOA); Settings UI path (live) and wallet-signed `POST /v2.0/api-keys/derive/` (coming soon)
- `concepts/on-chain-trading.mdx` — CLOB matching, complementary both-buy, on-chain settlement
- `guides/on-chain-first-order.mdx` — enable trading → signing-context → `LimitOrderIntent` → create

### Changed — navigation

`docs.json` updates:

- **Get Started**: added `guides/get-api-keys` after Introduction
- **On-chain trading**: new Documentation group (`concepts/on-chain-trading`, `guides/on-chain-first-order`)
- **Guides**: added `guides/get-api-keys`

### Changed — cross-links

- `index.mdx`, `introduction.mdx`, `authentication.mdx`: keys guide + Coming soon on-chain notes
- `authentication.mdx`: case-sensitive HMAC sort warning
- `concepts/orders.mdx`, `concepts/currencies.mdx`, `guides/placing-a-bet.mdx`, `api-reference/orders/create.mdx`, `api-reference/me/safe.mdx`: Coming soon notes (no new live request fields)
- `AGENTS.md`: Coming soon convention and Web3 terminology
- `guides/mcp.mdx`: Settings path now **API keys**, with a link to the keys guide

## 2026-07-10 — Inline API URLs in examples

### Changed

- Replaced `{apiUrl}` / snippet-variable tags in MDX with literal `https://api.futuur.com/v2.0` (and related) values. Mintlify does not interpolate imported consts inside page code fences.
- `snippets/constants.mdx` remains the canonical list of URL/Pusher values for authors and agents.
- Updated `AGENTS.md` and sync-skill guidance accordingly.

## 2026-07-10 — Centralize API URL constants in MDX

### Added

- `snippets/constants.mdx` — shared `baseUrl`, `apiVersion`, `apiUrl`, `schemaUrl`, and Pusher constants (canonical values for docs authors).

### Changed

- All API reference pages, guides, `authentication.mdx`, and `introduction.mdx` use versioned URLs (`https://api.futuur.com/v2.0/events/`, not unversioned hosts).

## 2026-07-10 — Sync with local API schema (websocket)

Refreshed `Futuur API Documentation (v2.0).json` from [http://127.0.0.1:8000/docs/schema/](http://127.0.0.1:8000/docs/schema/) (local Django dev server).

### Added — websocket / realtime docs

- `api-reference/websocket/overview.mdx` — Pusher channel and event catalog, private channel HMAC auth, and payload reference aligned with the OpenAPI `Websocket` tag.

### Changed — navigation and cross-links

- `docs.json`: new **Realtime** group under API Reference with `websocket/overview`.
- `introduction.mdx`: realtime bullet and Websocket overview card.
- `guides/reading-the-order-book.mdx`: section on `order-book-update` refetch pings.
- `.cursor/skills/sync-futuur-api-docs/reference.md`: websocket page mapping.

### REST alignment

Compare script (`--env local`) reported no endpoint, parameter, or tracked schema diffs against the refreshed baseline.

## 2026-06-25 — Sync with live API schema

Refreshed `Futuur API Documentation (v2.0).json` from [https://api.futuur.com/docs/schema/](https://api.futuur.com/docs/schema/).

### Added — new endpoint pages

- `api-reference/events/get-tax.mdx` — `GET /events/{id}/get_tax/`. Returns play money and real money tax rates for an event. No authentication required.
- `api-reference/markets/order-book.mdx` — `GET /markets/{id}/book/`. Replaces the removed event-scoped order book endpoint. No authentication required.
- `api-reference/orders/batch-update.mdx` — `POST /orders/batch-update/`. Updates 1–20 open limit orders in one request, with optional `Idempotency-Key`.
- `api-reference/wagers/rebates.mdx` — `GET /wagers/rebates/`. Returns current rebated maker fees, with optional `date` and `event` filters.

### Removed — deprecated endpoint pages

- `api-reference/events/live-data.mdx` — `GET /events/{id}/live_data/` removed from the live API.
- `api-reference/events/order-book.mdx` — `GET /events/{id}/order_book/` replaced by `GET /markets/{id}/book/`.

### Changed — navigation

`docs.json` updates:

- **Events**: removed `live-data` and `order-book`; added `get-tax`.
- **Markets**: new group with `order-book`.
- **Orders**: added `batch-update` after `batch-create`.
- **Wagers**: added `rebates`.

### Changed — cross-links and guides

- `api-reference/events/retrieve.mdx`, `concepts/events-and-markets.mdx`, and `introduction.mdx`: removed `live_data` references; live events use `live=true` on list plus retrieve polling.
- `guides/placing-a-bet.mdx`, `guides/selling-a-position.mdx`, and `guides/reading-the-order-book.mdx`: order book examples now call `GET /markets/{id}/book/`.
- `concepts/orders.mdx`: documents batch update alongside batch create and cancel.

## 2026-06-02 — Sync with live API schema

Refreshed `Futuur API Documentation (v2.0).json` from [https://api.futuur.com/docs/schema/](https://api.futuur.com/docs/schema/). The compare script reported no endpoint, parameter, or tracked schema diffs against the previous baseline.

### Changed — wager schema alignment

- `api-reference/wagers/list.mdx` and `api-reference/wagers/retrieve.mdx`: response fields now match `WagerList` / `WagerDetail` (removed invented fields such as `avg_price`, `current_value`, `market_detail`, and `event_detail`).
- `api-reference/events/wagers.mdx`: sample and field reference aligned with `WagerList`; documents a non-paginated array response.
- `concepts/wagers.mdx`: added `cancelled` to the status table.

### Changed — guide fixes

- `guides/selling-a-position.mdx`: `position` values use `long` / `short`; order book array key is `bid`.
- `guides/placing-a-bet.mdx`: order book keys use `bid` / `ask` per `OrderBook` schema.

## 2026-05-29 — Sync with live API schema

Refreshed `Futuur API Documentation (v2.0).json` from [https://api.futuur.com/docs/schema/](https://api.futuur.com/docs/schema/) and aligned Mintlify pages with the current v2.0 spec.

### Added — new endpoint pages

- `api-reference/events/live-data.mdx` — `GET /events/{id}/live_data/`. Returns up-to-date `EventDetail` for live markets. No authentication required.
- `api-reference/me/balances.mdx` — `GET /me/balances/`. Returns per-currency ledger balances with optional `?currency=` filter.

### Changed — navigation

`docs.json` now lists the new pages:

- **Events**: added `live-data` after `retrieve`.
- **Account**: added `balances` after `information`.

### Changed — event schema alignment

- `api-reference/events/list.mdx`: response now documents the `pagination` wrapper and `EventList` fields (`status`, `resolution_mode`, `bet_end_date`, `category` array, `markets`, volume fields).
- `api-reference/events/retrieve.mdx`: response updated to match `EventDetail` and `MarketList` shapes; links to the new live-data endpoint.
- `concepts/events-and-markets.mdx`: replaced `linked_prices` / `independent` correlation docs with `resolution_mode` (`exclusive` / `non_exclusive`); updated status enum and field names.

### Changed — account schema alignment

- `api-reference/me/information.mdx`: documents `wallet` (currency-keyed dict) and `email_confirmed` instead of flat `*_balance` fields and `is_email_confirmed`; links to the new balances endpoint.

### Changed — cross-links

- `introduction.mdx`: mentions live data and balances; adds a My balances card.
- `guides/mcp.mdx`: `get_user_profile` description links to the balances endpoint.

### Changed — pagination and ranking alignment

- `api-reference/orders/list.mdx`: response now uses the `pagination` object (`total`, `next`, `previous`, `page_size`, `offset`) plus `results`, matching `PaginatedLimitOrderList`.
- `api-reference/wagers/list.mdx`: same pagination shape, matching `PaginatedWagerListList`.
- `api-reference/me/ranking.mdx`: response updated to the `UserPrivateRanking` schema — a single `ranking` string field.

## 2026-05-13 — Sync with API v2.0 OpenAPI spec

Aligned the Mintlify documentation with `Futuur API Documentation (v2.0).json`.

### Added — new endpoint pages

- `api-reference/events/related-events.mdx` — `GET /events/{id}/related_events/`. Returns a list of events related to the source event by topic, category, and recent activity. No authentication required.
- `api-reference/me/safe.mdx` — `POST /me/safe/`. Registers a Safe smart account address for the authenticated user. Now documents the correct request body (`safe_address` + `chain_id`) and links back to the full `UserPrivate` response shape.
- `api-reference/orders/batch-create.mdx` — `POST /orders/batch/`. Submits 1–20 limit orders in a single request, supports the `Idempotency-Key` header, and documents the new per-item result envelope plus `cancelled_existing_order_ids`.
- `api-reference/orders/batch-cancel.mdx` — `POST /orders/batch-cancel/`. Cancels a list of orders by ID and returns per-item success/error results.
- `api-reference/orders/cancel-all.mdx` — `POST /orders/cancel-all/`. Cancels every active order on the account, optionally scoped by `event` or `market`, and returns `canceled_order_ids` and `processing_order_ids`.

### Changed — navigation

`docs.json` now lists the new pages under their respective groups:

- **Events**: added `related-events` after `price-history`.
- **Orders**: added `batch-create`, `batch-cancel`, and `cancel-all` alongside the existing list/create/cancel pages.
- **Account**: added `safe` after `ranking`.

### Changed — `position` enum normalized to `long` / `short`

The API now exposes the full enum names `long` and `short` (it previously used `l` / `s`). All affected pages were updated:

- `api-reference/orders/create.mdx`, `api-reference/orders/list.mdx`
- `api-reference/wagers/list.mdx`, `api-reference/wagers/retrieve.mdx`
- `api-reference/events/order-book.mdx`
- `concepts/orders.mdx`, `concepts/currencies.mdx`
- `guides/placing-a-bet.mdx`, `guides/selling-a-position.mdx`, `guides/reading-the-order-book.mdx`

Code examples, response samples, parameter tables, and prose now use the full `long` / `short` values.

### Changed — existing pages

- `api-reference/orders/create.mdx`: added the optional `Idempotency-Key` header section so repeat POSTs with the same body return the stored response instead of creating a duplicate order.
- `api-reference/events/actions.mdx`: added the `aggregate_by_orders` query parameter (default `true`).
- `api-reference/events/order-book.mdx`: response-shape correction — the top-level arrays are `bid` and `ask` (singular) per the OpenAPI spec, not `bids` / `asks`. Each level now also documents `total_fees` and `cumulative_fees`. The same fix was applied to `guides/reading-the-order-book.mdx`, including the example JSON, field reference, and Python snippets.
- `api-reference/events/retrieve.mdx`: the inline mention of related events now links to the dedicated `related-events` page.
- `api-reference/me/information.mdx`: replaced the inline Safe registration section (which previously documented an incorrect `{"address": ...}` body) with a link to the new `me/safe` page.
- `concepts/orders.mdx`: the intro paragraph now mentions the batch-create, batch-cancel, and cancel-all helpers.

### Not changed

- `authentication.mdx`, `rate-limits.mdx`, `concepts/events-and-markets.mdx`, `concepts/wagers.mdx`, `introduction.mdx`, and `index.mdx` did not contain stale enum values or references to the new endpoints and were left as-is.
