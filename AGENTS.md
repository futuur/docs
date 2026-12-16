> **First-time setup**: Customize this file for your project. Prompt the user to customize this file for their project.
> For Mintlify product knowledge (components, configuration, writing standards),
> install the Mintlify skill: `npx skills add https://mintlify.com/docs`

# Documentation project instructions

## About this project

- This is a documentation site built on [Mintlify](https://mintlify.com)
- Pages are MDX files with YAML frontmatter
- Configuration lives in `docs.json`
- Run `mint dev` to preview locally
- Run `mint broken-links` to check links
- After Django/API changes, invoke the **sync-futuur-api-docs** skill (`.cursor/skills/sync-futuur-api-docs/`) to align MDX with https://api.futuur.com/docs/schema/

## Terminology

- **Event** (not Question), **market** (not Outcome)
- **HMAC public/private key** — L2 HTTP auth (`Key` / `Timestamp` / `HMAC`, SHA-512)
- **API trading key** (trading key; technically a session key with `purpose: "api"`) — `0x` + 64 hex private key created at https://futuur.com/a/settings/api; signs `LimitOrderIntent`, cannot withdraw, expires. Every account can create one: wallet, email, Google
- **Owner wallet key** — private key of the wallet that owns the Safe; wallet logins only (email and Google cannot export it); signs `DeriveApiKey`, a `SessionDelegation` through the API, and the enable-trading UserOperation
- A `LimitOrderIntent` may be signed by a trading key or the owner wallet key, never by the HMAC pair. Env var: `FUTUUR_ORDER_SIGNING_KEY` wherever either key signs an order; `FUTUUR_OWNER_KEY` only where the owner wallet is required. Variable name `signer`, not `owner`. Canonical page: `/guides/move-bot-to-signed-orders` (`#which-key-signs-your-orders`)
- **L1 / L2** — wallet EIP-712 vs HMAC HTTP. HMAC never replaces the wallet signature.
- Do not use Polymarket header names (`POLY_*`), SHA-256 HMAC, or a passphrase

## Live and coming soon (on-chain)

- Live since the 14 Dec 2026 cutover (trading reopened 15 Dec 2026): play money (`OOM`) orders are signed by the wallet and settle on-chain on Base (chain ID 8453). Do not mark these pages "Coming soon".
- Live since 16 Dec 2026: session keys and API trading keys for play money (`OOM`). Do not mark `concepts/session-keys.mdx` or `guides/session-keys.mdx` "Coming soon"
- Not live: real money (`USDC`) on-chain, conditional tokens (split, merge, redeem), the Rust matching engine, inventory merge
- Pages about a feature that is not live open with a **Coming soon** `<Note>` and use frontmatter `tag: "Coming soon"`
- Do **not** add `api-reference/` pages for endpoints missing from production OpenAPI (`https://api.futuur.com/docs/schema/`)
  - Exception: an endpoint that is live and public, confirmed in the production code and by a request to `api.futuur.com`, may have a page before the schema lists it. Open the page with a `<Note>` that says so, and add the page to `scripts/docs_coverage_ignore.json` with a reason. Current cases: search, categories, tags, leaderboard, trading status, portfolio

## Help center

- User-facing help lives in `help/` (English) and `pt-br/help/` (Brazilian Portuguese); `help.mdx` and `pt-br/help.mdx` are the home pages. Terms and Privacy are in `legal/`
- Keep the same file names in both languages. When you change an English help page, update its Portuguese twin in the same pull request
- One topic per page, each question as an `##` heading so it gets its own anchor and search entry. Do not hide answers in accordions
- Escape dollar amounts as `\$` in help pages. LaTeX is on, so a bare `$` starts a formula
- Give every image alt text. Help images live in `images/help/<page>/`
- The `redirects` in `docs.json` map the old Notion help URLs to these pages. Do not remove them
- The API terminology and "Coming soon" rules below apply to the API docs, not to help pages

## Style preferences

{/* Add any project-specific style rules below */}

- Use active voice and second person ("you")
- Keep sentences concise — one idea per sentence
- Use sentence case for headings
- Bold for UI elements: Click **Settings**
- Code formatting for file names, commands, paths, and code references
- API URLs in MDX examples: use the literal base `https://api.futuur.com/v2.0` (see `snippets/constants.mdx` for the canonical values). Do not use `{apiUrl}` template tags — Mintlify does not interpolate imported consts inside page code fences.

## Values the admin can change

Some numbers are platform settings that Futuur changes from the admin without a release. The value in the backend code is only a default. The live value can differ.

- This covers the order creation rate limit, the wallet challenge rate limit, the taker fee rate, the maker reward rate, and any other setting the admin can override
- Never copy such a number from the backend code or from the OpenAPI text
- Read the live production value first: ask Futurino in Slack, or query the database MCP, whichever this session can reach
- If you cannot read the live value, do not state a number. Describe the limit or rate in words and point to the response that reports it (`429` with `Retry-After` for limits, `fee_rate` and `maker_reward_rate` on a fill for fees)
- When you state a live value, add that Futuur can change it and that integrators must not hard-code it
- Tell the user which values you could not confirm

## API playground

- Public GET reference pages carry an `api:` frontmatter line, which turns on the interactive playground. Their examples sit in `<RequestExample>` and `<ResponseExample>` with no `<CodeGroup>` inside
- Authenticated pages have no `api:` line: the playground cannot sign requests, and readers must not paste keys into it
- Every request example comes in cURL, Python, and JavaScript, in that order. The signing helper must match `authentication.mdx`

## Content boundaries

- Do not invent production request fields
- Do not document Polymarket-only products we do not have (Perps, Bridge, Combos, Builder Program, official SDKs)
- Do not document internal admin, Django flags, or preview-only hosts as if they were production
- After Django/API changes, use the **sync-futuur-api-docs** skill — OpenAPI remains the source of truth for live endpoints

## Keeping the docs complete

- `python scripts/docs_coverage.py` compares the public OpenAPI schema with these pages; the Docs coverage workflow runs it on pull requests and weekly. A new endpoint or field needs a page entry, or a reasoned entry in `scripts/docs_coverage_ignore.json`
- The script cannot see error codes, rate limits, websocket payloads or behaviour that is only in code: update `errors.mdx`, `rate-limits.mdx` and `api-reference/websocket/` by hand when the backend changes them
- A feature that is in staging or switched off in production gets a short section on `coming-soon.mdx`; move it to its live page when it ships
- Values that staff can change (fee rates, the order-create limit) follow "Values the admin can change" above: quote a figure only after reading it from production, mark it as a current value that can change, and name the response field that reports the real figure
- `changelog.mdx` is the published changelog: add an entry there whenever `CHANGELOG.md` or `WS-CHANGELOG.md` gets one
