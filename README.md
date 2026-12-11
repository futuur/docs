# Futuur API documentation

Source for the Futuur API documentation site. The site is built with [Mintlify](https://mintlify.com).

- Pages are MDX files with YAML frontmatter.
- Navigation and site configuration live in `docs.json`.
- Shared values and components live in `snippets/`.

## Preview locally

Install the [Mintlify CLI](https://www.npmjs.com/package/mint):

```bash
npm i -g mint
```

Run the preview from the repository root, where `docs.json` is located:

```bash
mint dev
```

View the preview at `http://localhost:3000`.

## Check links

```bash
mint broken-links
```

Run it before you open a pull request.

## Keep the docs in sync with the API

The production OpenAPI schema at `https://api.futuur.com/docs/schema/` is the source of truth for live endpoints. After a backend or API change, run the **sync-futuur-api-docs** skill in `.cursor/skills/sync-futuur-api-docs/` to align the MDX pages with the schema.

## Writing rules

Read [`AGENTS.md`](AGENTS.md) before you edit. It defines the terminology (event and market), the style rules, the Coming soon rules for on-chain trading, and the content boundaries.

Record notable changes in [`CHANGELOG.md`](CHANGELOG.md). See [`CONTRIBUTING.md`](CONTRIBUTING.md) for how to contribute.
