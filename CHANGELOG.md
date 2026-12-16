# Changelog

## 2026-12-16 — Signed-orders guide starts from the API trading key

### Changed

- `guides/move-bot-to-signed-orders.mdx`: starts from the API trading key, names the three secrets (HMAC key pair, API trading key, owner wallet key), and uses `FUTUUR_ORDER_SIGNING_KEY` in the examples. `FUTUUR_OWNER_KEY` stays only where the owner wallet is required.
- `guides/get-api-keys.mdx`, `concepts/session-keys.mdx`, `guides/session-keys.mdx`, `errors.mdx`, `glossary.mdx`, `faq.mdx`, `authentication.mdx`, `AGENTS.md`: same names, the trading key URL `https://futuur.com/a/settings/api`, and the `session_*` and "Intent signature does not recover" actions for a bot with no owner key.

### Fixed

- `reserve_nonce` is written as the string `"true"` everywhere.
- Python order-signing snippets use one `EIP712Domain` form.
- The example `max_usdc_raw` for a bid of 3 shares at 0.42 is `1296540` everywhere.

## 2026-12-16 — Session keys are live

Session keys are on production for play money (`OOM`). Checked against `futuur/core` `production` (`webapp/settings.py`, the session delegation code) and `futuur/webapp` `master` (`orderSigning.js`, `sessionKeys.js`, the wrong-wallet panel). This entry is written ahead of the switch and merges only once `SESSION_KEYS_ENABLED` is on in production.

### Changed

- The Futuur website uses session keys. You approve once: the first play-money bet after you sign in sets up a browser session key, and later bets need no wallet signature per order. Email and Google accounts sign the delegation in the background.
- API trading keys (session delegations with `purpose: "api"`) let a bot trade for an account whose wallet key cannot be exported. Create one in **Settings** → **API** → **Trading keys**.
- `coming-soon.mdx`: removed the session keys section. It is live.
- `concepts/session-keys.mdx`, `guides/session-keys.mdx`, `errors.mdx`: no longer tagged or described as coming soon. Lifetimes, the per-order cap, the rolling budget and the price guard are settings Futuur can change, so the pages state no figure for them. Read `expiry` and `maxMakerAmount` from the response.
- `concepts/on-chain-trading.mdx`, `environment.mdx`, `faq.mdx`, `guides/get-api-keys.mdx`, `guides/on-chain-first-order.mdx`, `guides/move-bot-to-signed-orders.mdx`: email and Google accounts are pointed to an API trading key instead of "not available".
- `faq.mdx`: new answer for a bet that shows **Reconnect your wallet**: sign out, sign in, bet again.
- `AGENTS.md`: session keys moved from "Not live" to live.

## 2026-12-15 — Weekly audit: play money on chain is live, new reference pages

Checked against `futuur/core` `production` (changes of 7 to 14 December) and the public OpenAPI schema. Coverage drift is back to zero.

### Added

- `api-reference/categories/retrieve.mdx` for `GET /categories/{id}/`.
- `api-reference/orders/retrieve.mdx` for `GET /orders/{id}/`, tagged Coming soon: the route is in the schema but answers `404` until Futuur enables it.
- `coming-soon.mdx`: sections for reading one order by ID and for the `X-RateLimit-*` response headers.
- `api-reference/events/list.mdx` and `concepts/crypto-up-down.mdx`: the `upcoming=true` filter, empty until Futuur enables upcoming windows.
- `api-reference/portfolio/list.mdx`: `past_bets` and the 15 response fields the page did not list.
- `authentication.mdx`: the keys of a deactivated account stop working and do not come back. This left `coming-soon.mdx` because it is live.
- `errors.mdx` and the signed-order pages: `order_intent_signature_malformed` (400).
- `concepts/real-money-availability.mdx`: which requests the country check covers.

### Fixed

- Play money (`OOM`) on chain is described in the present tense: live since the 14 December 2026 cutover, trading reopened 15 December. Fixed in `concepts/on-chain-trading.mdx`, `environment.mdx`, `coming-soon.mdx`, `guides/mcp.mdx`, `guides/move-bot-to-signed-orders.mdx` and `AGENTS.md`.
- `api-reference/events/list.mdx`: a `categories` filter that matches no category returns an empty list.
- `api-reference/leaderboard/list.mdx`: an unknown `category` or `tag` returns `404`; an invalid `time_frame` or `currency_mode` returns an empty list, not `400`.
- `api-reference/portfolio/maker.mdx`, `pnl.mdx`, `fills.mdx`: the `400` rows showed a body the API does not send.
- `api-reference/orders/fills.mdx`: a malformed order ID returns `404`.
- `authentication.mdx`: `Timestamp` is integer Unix seconds; the 300-second window applies when Futuur checks the timestamp.
- `api-conventions.mdx`: the list of response headers a browser script can read.

### Changed

- `scripts/docs_coverage_ignore.json`: removed nine page entries for routes the schema now lists, and the "not yet listed in the OpenAPI schema" notes on those pages. `api-reference/search.mdx` keeps its entry and note.
- `api-reference/categories/list.mdx`: the "Retrieve a category" section moved to its own page.

### Not confirmed this run

- The live fee values and the state of the new switches were asked for and not answered in time. Fee figures are unchanged from the values confirmed on 12 December.

## 2026-12-12 — Play money on-chain date corrected to 14 December

Play money (`OOM`) moves on chain on Monday 14 December 2026. The docs said 11 December.

### Changed

- The date on `guides/move-bot-to-signed-orders.mdx`, `concepts/on-chain-trading.mdx`, `environment.mdx`, `coming-soon.mdx`, `guides/mcp.mdx`, the 2026-12-11 entries of `changelog.mdx`, `WS-CHANGELOG.md`, and the on-chain line in `AGENTS.md`.
- The signed-orders guide and the changelog say that the API still accepts an unsigned `OOM` order until 14 December.
- Pages that describe the signed `OOM` flow without a date are unchanged. They link to `concepts/on-chain-trading.mdx`, which carries the date.

## 2026-12-12 — Docs round 2: new reference pages, examples in three languages, playground

### Added

- Reference pages for live public endpoints that the schema does not list yet: search, categories, tags, leaderboard, and trading status.
- `concepts/maker-rebates-program.mdx` and `concepts/real-money-availability.mdx`.
- `guides/funding.mdx`, `guides/migrate-to-v2.mdx`, and `faq.mdx`.
- cURL, Python, and JavaScript request examples on every reference page and on four guides.
- The interactive API playground on public GET reference pages.

### Fixed

- `errors.mdx`: added `RealMoneyForbiddenCountry` (403).
- `api-reference/orders/list.mdx`: a request without auth headers returns `200` with an empty list, not `401`.
- `api-conventions.mdx`: the idempotency example used `"position": "l"`. The API accepts `long` and `short`.
- `guides/placing-a-bet.mdx`: `price` on a market is an object keyed by currency.

### Changed

- `AGENTS.md`: live public endpoints may be documented before the schema lists them, with a note and an allow-list entry. New rules for the playground and examples.
- `.github/workflows/docs-coverage.yml`: the check runs on every pull request, so it can be a required check.

## 2026-12-12 — Live fee rates confirmed

### Fixed

- The play money (`OOM`) taker fee rate was shown as 5%. The live production value is 0%, so play money fills have no fee and no rebate today. The real money rate (5%) and the maker reward (80%) were confirmed against production and did not change. Fixed in `concepts/fees.mdx`, `concepts/orders.mdx`, `concepts/on-chain-trading.mdx`, the order book pages and the market making guide. Samples that show a fee are now real money samples.
- The order pages still quoted 30 order creation requests per minute. They now state no figure, like `rate-limits.mdx`.

## 2026-12-11 — Rate limit figure removed

### Fixed

- `rate-limits.mdx` — the page quoted 30 order creation requests per minute. That is the default in the backend code, not the live value: Futuur changes this limit from the admin. The page no longer states a number.

### Changed

- `AGENTS.md` and the `sync-futuur-api-docs` skill — a new rule for values the admin can change: read the live value before you quote it, and state no number when you cannot.

## 2026-12-11 — Docs coverage audit

Every page was checked against the production backend and the public OpenAPI schema. No API behavior changed.

### Added

- Quickstart, API conventions, fees and rebates, resolution and settlement, crypto Up/Down, a prediction markets primer, glossary, Coming soon, and a published changelog page.
- Guides for market making and for pagination and filtering.
- Reference pages for news events, `GET /me/balance/` and the avatar endpoint.
- `scripts/docs_coverage.py` and a GitHub workflow that compare the docs with the public schema on every pull request and weekly.

### Changed

- Corrections across the events, markets, orders, wagers, account, websocket, errors, rate limits and on-chain pages.
- Removed the duplicate `api-reference/events/tax.mdx`.

## 2026-12-11 — Play money trades on-chain

From 14 December 2026, play money (`OOM`) orders are signed by your wallet and settle on-chain on Base (chain ID 8453). This entry first said 11 December. Real money (`USDC`) works as before.

### Changed

- Every `OOM` limit order needs an EIP-712 order intent: call `POST /orders/signing-context/`, sign, then create the order. An unsigned order returns `400` with `order_intent_signature_required`.
- Selling `OOM` is a signed sell order.
- Before your first order, log in on the website once to get your Safe and turn on trading.
- `GET /wagers/rebates/` returns `rebates_earned` and `taker_fees_paid` for `OOM` and `USDC`.
- On-chain trading pages are no longer marked Coming soon.

### Added

- A signed order example in Python.
- Order fills: `GET /orders/{id}/fills/`.
- Portfolio endpoints and the event chart endpoint.
- Post-only orders and the `expired` order status.

### Still coming soon

- Real money on-chain, conditional tokens (split, merge, redeem), the Rust matching engine, and session keys, including API trading keys.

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
