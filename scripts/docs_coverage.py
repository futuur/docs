#!/usr/bin/env python3
"""Detect drift between the public Futuur OpenAPI schema and the Mintlify docs.

Standard library only (Python 3.11). Read-only: the only network call is a GET
of the public schema, and the only files written are the optional --json and
--markdown outputs.

Checks (issue codes):

  MISSING_PAGE         schema endpoint (path + method) with no docs page
  NOT_IN_NAVIGATION    .mdx page that docs.json does not list
  MISSING_FIELD        request parameter, request body field or top-level
                       response field in the schema, not mentioned on the page
  ORPHAN_PAGE          api-reference page whose endpoint is not in the schema
  ORPHAN_ENDPOINT_REF  a page documents one endpoint the schema does not have,
                       next to endpoints it does have
  DUPLICATE_NAV_ENTRY  the same page listed more than once in docs.json
  NAV_ENTRY_NO_FILE    docs.json lists a page that has no .mdx file
  MISSING_WS_CHANNEL / MISSING_WS_EVENT
                       channel or event in the schema's Websocket tag that the
                       websocket pages never mention

Exit codes: 0 clean (or --report-only), 1 drift found, 2 usage or load error.
"""

from __future__ import annotations

import argparse
import fnmatch
import http.client
import json
import re
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any, NamedTuple

DEFAULT_SCHEMA_URL = "https://api.futuur.com/docs/schema/"
DEFAULT_IGNORE_FILE = Path(__file__).with_name("docs_coverage_ignore.json")

HTTP_METHODS = ("get", "post", "put", "patch", "delete")
METHOD_RE = r"(?:GET|POST|PUT|PATCH|DELETE)"

# Pages under these prefixes describe things that are not REST paths (the
# websocket gateway is described by the schema's Websocket tag, not by `paths`).
NON_REST_PAGE_PREFIXES = ("api-reference/websocket/",)
# Orphan checks apply to these pages only (guides may mention any endpoint).
API_PAGE_PREFIX = "api-reference/"
WEBSOCKET_PAGE_PREFIX = "api-reference/websocket/"

SKIP_DIRS = {"node_modules", "snippets", "images"}

CODES = (
    "MISSING_PAGE",
    "NOT_IN_NAVIGATION",
    "MISSING_FIELD",
    "ORPHAN_PAGE",
    "ORPHAN_ENDPOINT_REF",
    "DUPLICATE_NAV_ENTRY",
    "NAV_ENTRY_NO_FILE",
    "MISSING_WS_CHANNEL",
    "MISSING_WS_EVENT",
)

REQUEST_KINDS = ("path", "query", "header", "cookie", "body")


class CoverageError(Exception):
    """A usage or load problem (exit code 2)."""


# --------------------------------------------------------------------------- #
# Schema loading
# --------------------------------------------------------------------------- #


MAX_SCHEMA_BYTES = 64 * 1024 * 1024


def fetch_schema(url: str, timeout: int, retries: int = 3) -> dict:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise CoverageError(f"Refusing to fetch non-http(s) schema URL: {url}")
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/vnd.oai.openapi+json, application/json;q=0.9",
            "User-Agent": "docs-coverage-check/1.0",
        },
    )
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                raw = resp.read(MAX_SCHEMA_BYTES + 1)
            if len(raw) > MAX_SCHEMA_BYTES:
                raise CoverageError(f"{url} is larger than {MAX_SCHEMA_BYTES} bytes; refusing to parse it.")
            return parse_schema_bytes(raw, source=url)
        except CoverageError:
            raise
        except urllib.error.HTTPError as exc:
            last_error = exc
            # A client error will not fix itself on retry (429 and 408 might).
            if 400 <= exc.code < 500 and exc.code not in (408, 429):
                break
            if attempt < retries:
                time.sleep(2 * attempt)
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(2 * attempt)
    raise CoverageError(f"Could not fetch {url}: {last_error}")


def load_schema_file(path: Path) -> dict:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise CoverageError(f"Cannot read schema file {path}: {exc}") from exc
    return parse_schema_bytes(raw, source=str(path))


def parse_schema_bytes(raw: bytes, source: str) -> dict:
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        spec = json.loads(text)
    except json.JSONDecodeError as exc:
        head = text.lstrip()[:12]
        if head.startswith(("openapi:", "---", "swagger:")):
            raise CoverageError(
                f"{source} is YAML. This script reads JSON only (stdlib has no YAML "
                "parser). The Futuur endpoint serves JSON by default; fetch it with "
                "'Accept: application/vnd.oai.openapi+json'."
            ) from exc
        raise CoverageError(f"{source} is not valid JSON: {exc}") from exc
    if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
        raise CoverageError(f"{source} does not look like an OpenAPI document (no 'paths' object).")
    for key in ("info", "components"):
        if not isinstance(spec.get(key) or {}, dict):
            raise CoverageError(f"{source}: '{key}' must be an object.")
    return spec


# --------------------------------------------------------------------------- #
# Endpoint and field normalisation
# --------------------------------------------------------------------------- #


def strip_version(path: str) -> str:
    return re.sub(r"^/v\d+(?:\.\d+)?(?=/|$)", "", path)


def display_path(path: str) -> str:
    path = strip_version(path)
    if not path.startswith("/"):
        path = "/" + path
    return path


# A path segment that stands for "any id": {id}, :id or <id>.
PLACEHOLDER_SEG_RE = re.compile(r"\{[^}/]*\}|<[^>/]*>|:[A-Za-z_]\w*")
# A segment that is clearly an example value, not a name: 42, a UUID, 0xabc...
EXAMPLE_SEG_RE = re.compile(
    r"\d+|0x[0-9a-fA-F]+|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def _segments(path: str) -> list[str]:
    p = display_path(path).split("?")[0].split("#")[0]
    return [s for s in p.split("/") if s]


def endpoint_key(method: str, path: str) -> str:
    """Comparison key: method, no version prefix, no trailing slash, {} for params."""
    segs = ["{}" if PLACEHOLDER_SEG_RE.fullmatch(s) else s for s in _segments(path)]
    return f"{method.upper()} /" + "/".join(segs)


def endpoint_label(method: str, path: str) -> str:
    return f"{method.upper()} {display_path(path)}"


def placeholder_positions(path: str) -> list[int]:
    """Segment indexes (version prefix and trailing slash ignored) that are path parameters."""
    return [i for i, s in enumerate(_segments(path)) if PLACEHOLDER_SEG_RE.fullmatch(s)]


def path_param_index(path: str, name: str) -> int | None:
    """Segment index of the schema path parameter `name` in `path`, if it is there."""
    for i, s in enumerate(_segments(path)):
        if s == "{" + name + "}":
            return i
    return None


def resolve_key(key: str, schema_keys: set[str]) -> str:
    """Map a documented endpoint key onto a schema key.

    An exact match wins. Otherwise a literal example value (`/events/123/`) may
    stand for a `{}` segment of exactly one schema endpoint. A made-up literal
    segment (`/me/foo/`) never does, so it still shows up as an orphan.
    """
    if key in schema_keys:
        return key
    method, _, path = key.partition(" ")
    segs = [s for s in path.split("/") if s]
    hits = []
    for cand in schema_keys:
        cm, _, cpath = cand.partition(" ")
        csegs = [s for s in cpath.split("/") if s]
        if cm != method or len(csegs) != len(segs):
            continue
        if all(c == d or (c == "{}" and EXAMPLE_SEG_RE.fullmatch(d)) for c, d in zip(csegs, segs)):
            hits.append(cand)
    return hits[0] if len(hits) == 1 else key


def _dict(node: Any) -> dict:
    return node if isinstance(node, dict) else {}


def _list(node: Any) -> list:
    return node if isinstance(node, list) else []


class Spec:
    """Resolve the bits of OpenAPI this script needs."""

    def __init__(self, doc: dict):
        self.doc = doc

    def deref(self, node: Any, _depth: int = 0) -> Any:
        while isinstance(node, dict) and "$ref" in node and _depth < 32:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                return {}
            target: Any = self.doc
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or part not in target:
                    return {}
                target = target[part]
            node = target
            _depth += 1
        return node if isinstance(node, dict) else {}

    def properties(self, node: Any, _seen: tuple[int, ...] = ()) -> dict[str, dict]:
        """Merged properties of an object schema (allOf/oneOf/anyOf are unioned)."""
        schema = self.deref(node)
        if not schema or id(schema) in _seen:
            return {}
        seen = _seen + (id(schema),)
        out: dict[str, dict] = {}
        for key in ("allOf", "oneOf", "anyOf"):
            for sub in _list(schema.get(key)):
                out.update(self.properties(sub, seen))
        for name, prop in _dict(schema.get("properties")).items():
            out[name] = prop if isinstance(prop, dict) else {}
        return out

    def flag(self, prop: dict, flag: str) -> bool:
        if prop.get(flag):
            return True
        if self.deref(prop).get(flag):
            return True
        for sub in _list(prop.get("allOf")):
            if self.deref(sub).get(flag):
                return True
        return False

    def array_items(self, node: Any, _depth: int = 0) -> dict | None:
        """The item schema if `node` is an array (also through allOf), else None."""
        schema = self.deref(node)
        if schema.get("type") == "array" or "items" in schema:
            return _dict(schema.get("items"))
        if _depth < 8:
            for sub in _list(schema.get("allOf")):
                found = self.array_items(sub, _depth + 1)
                if found is not None:
                    return found
        return None

    def operations(self) -> dict[str, dict]:
        """label -> {method, path, key, op, params}"""
        out: dict[str, dict] = {}
        for path, item in _dict(self.doc.get("paths")).items():
            if not isinstance(item, dict):
                continue
            shared = _list(item.get("parameters"))
            for method in HTTP_METHODS:
                op = item.get(method)
                if not isinstance(op, dict):
                    continue
                params = [self.deref(p) for p in shared + _list(op.get("parameters"))]
                # An operation-level parameter replaces a path-level one with the same name and place.
                own = {(p.get("in"), p.get("name")) for p in (self.deref(q) for q in _list(op.get("parameters")))}
                params = [p for i, p in enumerate(params)
                          if i >= len(shared) or (p.get("in"), p.get("name")) not in own]
                out[endpoint_label(method, path)] = {
                    "method": method.upper(),
                    "path": display_path(path),
                    "key": endpoint_key(method, path),
                    "op": op,
                    "params": params,
                }
        return out


def schema_fields(spec: Spec, entry: dict) -> list[tuple[str, str]]:
    """Return [(kind, name)] for the operation: request side then response side."""
    fields: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, name: str) -> None:
        if (kind, name) not in seen:
            seen.add((kind, name))
            fields.append((kind, name))

    for p in entry["params"]:
        loc, name = p.get("in"), p.get("name")
        if loc in REQUEST_KINDS and isinstance(name, str):
            add(loc, name)

    body = spec.deref(entry["op"].get("requestBody"))
    content = _dict(body.get("content"))
    chosen = _dict(content.get("application/json") or next(iter(content.values()), None))
    if chosen:
        node = chosen.get("schema")
        items = spec.array_items(node)  # a body that is a list of objects: use the object fields
        for name, prop in spec.properties(items if items is not None else node).items():
            if not spec.flag(prop, "readOnly"):
                add("body", name)

    responses = _dict(entry["op"].get("responses"))
    for code in sorted(str(c) for c in responses if str(c).startswith("2")):
        resp = spec.deref(responses.get(code))
        rc = _dict(resp.get("content"))
        media = _dict(rc.get("application/json") or next(iter(rc.values()), None))
        if not media:
            continue
        node = media.get("schema")
        items = spec.array_items(node)
        target = items if items is not None else node
        props = spec.properties(target)
        for name, prop in props.items():
            if not spec.flag(prop, "writeOnly"):
                add("response", name)
        # A `results` list (paginated or not): its row fields are expected too.
        if "results" in props:
            row_items = spec.array_items(props["results"])
            for name, prop in spec.properties(row_items).items():
                if not spec.flag(prop, "writeOnly"):
                    add("response", name)
        break  # first success response only
    return fields


def websocket_catalog(doc: dict) -> dict[str, list[str]]:
    """Channel and event names from the Websocket tag's markdown tables."""
    tag = next((t for t in _list(doc.get("tags")) if isinstance(t, dict) and t.get("name") == "Websocket"), None)
    if not tag:
        return {"channels": [], "events": []}
    text = tag.get("description") if isinstance(tag.get("description"), str) else ""
    channels: list[str] = []
    events: list[str] = []
    section = ""
    for line in text.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip().lower()
            continue
        m = re.match(r"\|\s*`([^`]+)`\s*\|", line)
        if not m:
            continue
        name = m.group(1)
        if section == "channels":
            channels.append(name)
        elif section == "events at a glance":
            events.append(name)
    return {"channels": sorted(set(channels)), "events": sorted(set(events))}


# --------------------------------------------------------------------------- #
# Docs scanning
# --------------------------------------------------------------------------- #

FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+\S")
DOC_ENDPOINT_RE = re.compile(rf"^\s*({METHOD_RE})\s+(https?://\S+|/\S*)")
INLINE_ENDPOINT_RE = re.compile(rf"`({METHOD_RE})\s+(https?://[^\s`]+|/[^\s`]*)`")
FRONTMATTER_ENDPOINT_RE = re.compile(rf"\b({METHOD_RE})\s+(https?://\S+|/\S*)")

# <ParamField query="x" ...> and <ResponseField name="x" ...>: the attribute names the kind.
FIELD_TAG_RE = re.compile(r"<(ParamField|ResponseField)\b([^>]*)>")
FIELD_ATTR_RE = re.compile(
    r"""\b(name|query|body|path|header|param|cookie)=(?:"([^"]+)"|'([^']+)'|\{\s*["'`]([^"'`]+)["'`]\s*\})"""
)
CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
IDENT_RE = re.compile(r"[A-Za-z_][\w\-]*(?:\.[A-Za-z_][\w\-]*)*")
KEY_RE = re.compile(r"""["']([\w.\-\[\]]+)["']\s*:""")
QS_RE = re.compile(r"[?&]([\w\[\].\-]+)=")
HEADER_FLAG_RE = re.compile(r"""(?:--header|-H)\s+["']?([\w\-]+):""")
BARE_HEADER_RE = re.compile(r"(?m)^\s*([A-Za-z][\w\-]+):\s")
NO_BODY_RE = re.compile(
    r"(?i)\b(?:does not|doesn't|do not) (?:accept|take|require|need|have) (?:a |any )?(?:request )?body\b"
    r"|\bno request body\b|\bnot accept a request body\b"
)
# A section that points at another one ("Takes the same body") shares that page's fields.
SAME_AS_RE = re.compile(
    r"(?i)\bsame (?:request |response )?(?:body|fields?|parameters?|query|payload|arguments?|object|shape)\b"
    r"|\bsame as\b|\bas (?:above|before)\b"
)
OWN_HOSTS = ("futuur.com", "localhost", "127.0.0.1")


def endpoint_from_doc(method: str, target: str) -> str:
    target = target.rstrip(".,;:)")
    if re.match(r"https?://", target):
        target = urllib.parse.urlparse(target).path or "/"
    return endpoint_key(method, target)


def _own_host(target: str) -> bool:
    """True for a relative path or a futuur.com / local URL. Calls to other hosts are not ours."""
    if not re.match(r"https?://", target):
        return True
    host = (urllib.parse.urlparse(target).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in OWN_HOSTS)


class Decl(NamedTuple):
    key: str  # comparison key as written in the docs
    text: str  # display text, e.g. "GET https://api.futuur.com/v2.0/orders/"
    placeholders: tuple[int, ...]  # segment indexes written as {x}, :x or <x>
    span: tuple[int, int] | None  # body lines [start, end) of the section that owns it


class Tokens:
    """Names a block of text mentions, with the kind of evidence."""

    def __init__(self, text: str):
        self.any: set[str] = set()  # code spans, table cells, JSON keys, query keys, headers
        self.by_kind: dict[str, set[str]] = defaultdict(set)  # <ParamField query=...>, <ResponseField name=...>
        for tag in FIELD_TAG_RE.finditer(text):
            is_response = tag.group(1) == "ResponseField"
            for m in FIELD_ATTR_RE.finditer(tag.group(2)):
                value = next(g for g in m.groups()[1:] if g)
                attr = m.group(1)
                if attr in ("name", "param"):
                    self.by_kind["response" if is_response else "any"].add(value)
                else:
                    self.by_kind[attr].add(value)
        self.any |= self.by_kind.pop("any", set())
        for m in CODE_SPAN_RE.finditer(text):
            for ident in IDENT_RE.findall(m.group(1)):
                self.any.add(ident)
                if "." in ident:
                    self.any.update(ident.split("."))
        for rx in (KEY_RE, QS_RE, HEADER_FLAG_RE, BARE_HEADER_RE):
            for m in rx.finditer(text):
                self.any.add(m.group(1))
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("|"):
                for cell in s.strip("|").split("|"):
                    cell = cell.strip().strip("*`\\ ")
                    if re.fullmatch(r"[\w.\-\[\]]+", cell):
                        self.any.add(cell)
                        if "." in cell:
                            self.any.update(cell.split("."))
        self.any_lower = {t.lower() for t in self.any}
        self.header_lower = {t.lower() for t in self.by_kind.get("header", ())}
        self.no_body = bool(NO_BODY_RE.search(text))

    def mentions(self, kind: str, name: str) -> bool:
        if kind == "header":
            low = name.lower()
            return low in self.any_lower or low in self.header_lower
        return name in self.any or name in self.by_kind.get(kind, ())


class Page:
    def __init__(self, rel: str, text: str):
        self.rel = rel  # posix path without extension
        self.text = text
        self.decls: list[Decl] = []
        self.declared: dict[str, str] = {}  # key -> display text (first wins)
        self.lines: list[str] = []
        self._headings: list[tuple[int, int]] = []  # (body line, level)
        self._view_cache: dict[str, Tokens] = {}
        self._parse()
        self.declared = {}
        for d in self.decls:
            self.declared.setdefault(d.key, d.text)
        self.whole = Tokens("\n".join(self.lines))
        self.no_body = self.whole.no_body

    def _parse(self) -> None:
        body = self.text
        fm: dict[str, str] = {}
        m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n?", body, re.S)
        if m:
            for line in m.group(1).splitlines():
                k, sep, v = line.partition(":")
                if sep:
                    fm[k.strip()] = v.strip().strip("'\"")
            body = body[m.end():]
        self.lines = body.splitlines()
        for key in ("api", "openapi"):
            if key in fm:
                fe = FRONTMATTER_ENDPOINT_RE.search(fm[key])
                if fe:
                    self._declare(fe.group(1), fe.group(2), None)

        # Fences and headings count on any page (a guide that opens a step with
        # "POST /v2.0/..." documents that call). Table rows only count on
        # api-reference pages, because guides use tables to list endpoints they
        # merely mention (for example in rate-limit tables).
        is_api_page = self.rel.startswith(API_PAGE_PREFIX)
        in_fence = False
        first_line_pending = False
        pending: list[tuple[str, str, int | None]] = []  # (method, target, line or None)
        for i, line in enumerate(self.lines):
            if FENCE_RE.match(line):
                in_fence = not in_fence
                first_line_pending = in_fence
                continue
            if in_fence:
                if first_line_pending and line.strip():
                    first_line_pending = False
                    em = DOC_ENDPOINT_RE.match(line)
                    if em:
                        pending.append((em.group(1), em.group(2), i))
                continue
            hm = HEADING_RE.match(line)
            if hm:
                self._headings.append((i, len(hm.group(1))))
                for em in INLINE_ENDPOINT_RE.finditer(line):
                    pending.append((em.group(1), em.group(2), i))
            elif line.lstrip().startswith("#"):
                for em in INLINE_ENDPOINT_RE.finditer(line):
                    pending.append((em.group(1), em.group(2), i))
            elif is_api_page and line.lstrip().startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if cells:
                    for em in INLINE_ENDPOINT_RE.finditer(cells[0]):
                        pending.append((em.group(1), em.group(2), None))  # an overview table owns no section
        for method, target, line_no in pending:
            self._declare(method, target, line_no)

    def _section(self, line_no: int | None) -> tuple[int, int] | None:
        """Body lines of the heading section that contains `line_no`."""
        if line_no is None:
            return None
        owner = None
        for h in self._headings:
            if h[0] <= line_no:
                owner = h
            else:
                break
        if owner is None:
            return None
        end = len(self.lines)
        for h in self._headings:
            if h[0] > owner[0] and h[1] <= owner[1]:
                end = h[0]
                break
        return (owner[0], end)

    def _declare(self, method: str, target: str, line_no: int | None) -> None:
        target = target.rstrip(".,;:)")
        if not _own_host(target):
            return
        path = (urllib.parse.urlparse(target).path or "/") if re.match(r"https?://", target) else target
        self.decls.append(Decl(
            key=endpoint_from_doc(method, target),
            text=f"{method} {target}",
            placeholders=tuple(placeholder_positions(path)),
            span=self._section(line_no),
        ))

    def bind(self, schema_keys: set[str]) -> None:
        """Re-key every declaration onto the schema endpoint it documents."""
        self.decls = [d._replace(key=resolve_key(d.key, schema_keys)) for d in self.decls]
        self.declared = {}
        for d in self.decls:
            self.declared.setdefault(d.key, d.text)
        self._view_cache.clear()

    def placeholders_for(self, key: str) -> set[int]:
        return {i for d in self.decls if d.key == key for i in d.placeholders}

    def view(self, key: str) -> Tokens:
        """What the page says about `key`.

        A page that documents several endpoints is read per section: text that
        sits in another endpoint's section is left out, so a request field
        documented for one endpoint does not count for its neighbour. Text
        outside every endpoint's section (the intro, shared notes) counts for all.
        """
        if key in self._view_cache:
            return self._view_cache[key]
        own = [d.span for d in self.decls if d.key == key and d.span]
        others = [d.span for d in self.decls if d.key != key and d.span]
        skip: set[int] = set()
        if SAME_AS_RE.search("\n".join(l for lo, hi in own for l in self.lines[lo:hi])):
            others = []  # the section says "same body as above": read the whole page
        for lo, hi in others:
            if any(lo < ohi and olo < hi for olo, ohi in own):
                continue  # shares a section with this endpoint: read it
            skip.update(range(lo, hi))
        if not skip:
            tokens = self.whole
        else:
            tokens = Tokens("\n".join(l for i, l in enumerate(self.lines) if i not in skip))
        self._view_cache[key] = tokens
        return tokens


def load_mintignore(root: Path) -> list[str]:
    path = root / ".mintignore"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    return [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]


def mint_ignored(rel_file: str, patterns: list[str]) -> bool:
    """Gitignore-style subset: `dir/`, `*.draft.mdx`, `path/to/file.mdx`. Mintlify does not publish these."""
    parts = rel_file.split("/")
    for pat in patterns:
        pat = pat.lstrip("/")
        if pat.endswith("/"):
            name = pat.rstrip("/")
            if "/" in name:
                if rel_file.startswith(name + "/"):
                    return True
            elif any(fnmatch.fnmatchcase(part, name) for part in parts[:-1]):
                return True
        elif "/" in pat:
            if fnmatch.fnmatchcase(rel_file, pat) or rel_file.startswith(pat + "/"):
                return True
        elif any(fnmatch.fnmatchcase(part, pat) for part in parts):
            return True
    return False


def discover_pages(root: Path) -> dict[str, Page]:
    pages: dict[str, Page] = {}
    ignore = load_mintignore(root)
    for path in sorted(root.rglob("*.mdx")):
        rel_parts = path.relative_to(root).parts
        if any(p.startswith(".") or p in SKIP_DIRS for p in rel_parts[:-1]):
            continue
        if mint_ignored("/".join(rel_parts), ignore):
            continue
        rel = "/".join(rel_parts)[: -len(".mdx")]
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        pages[rel] = Page(rel, text)
    return pages


def load_navigation(root: Path) -> list[str]:
    path = root / "docs.json"
    if not path.exists():
        raise CoverageError(f"docs.json not found in {root}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise CoverageError(f"docs.json is not valid JSON: {exc}") from exc
    if not isinstance(cfg, dict):
        raise CoverageError("docs.json must contain a JSON object.")
    entries: list[str] = []

    def add(item: str) -> None:
        item = item.strip()
        # External links and OpenAPI operation entries ("GET /events") are not .mdx pages.
        if "://" in item or re.match(rf"{METHOD_RE}\s", item):
            return
        entries.append(item.strip("/").removesuffix(".mdx"))

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "pages" and isinstance(value, list):
                    for item in value:
                        if isinstance(item, str):
                            add(item)
                        else:
                            walk(item)
                elif key == "root" and isinstance(value, str):
                    add(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(cfg.get("navigation", cfg))
    return entries


# --------------------------------------------------------------------------- #
# Allow-list
# --------------------------------------------------------------------------- #


class Allow:
    def __init__(self, data: dict, source: str):
        self.source = source
        self.endpoints = self._section(data, "endpoints", ("endpoint",))
        self.fields = self._section(data, "fields", ("endpoint", "field"))
        self.pages = self._section(data, "pages", ("page",))
        self.websocket = self._section(data, "websocket", ("name",))
        self.used: set[tuple[str, int]] = set()

    @staticmethod
    def _section(data: dict, name: str, required: tuple[str, ...]) -> list[dict]:
        entries = data.get(name, [])
        if not isinstance(entries, list):
            raise CoverageError(f"Allow-list '{name}' must be a list.")
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise CoverageError(f"Allow-list {name}[{i}] must be an object.")
            for key in required:
                if not isinstance(entry.get(key), str) or not entry[key].strip():
                    raise CoverageError(f"Allow-list {name}[{i}] needs a non-empty '{key}'.")
            if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
                raise CoverageError(
                    f"Allow-list {name}[{i}] needs a non-empty 'reason' explaining why it is not documented."
                )
        return entries

    @staticmethod
    def _forms(text: str) -> tuple[str, str]:
        """(label form, key form) of 'METHOD /path' or of a wildcard pattern.

        The key form ignores a trailing slash and the names inside {braces}, so
        'GET /events/{event_id}' matches the schema's 'GET /events/{id}/'.
        """
        parts = text.split(None, 1)
        if len(parts) == 2 and parts[0].upper() in {m.upper() for m in HTTP_METHODS}:
            method, path = parts[0].upper(), parts[1]
            return f"{method} {display_path(path)}", f"{method} /" + "/".join(
                "{}" if PLACEHOLDER_SEG_RE.fullmatch(seg) else seg for seg in _segments(path))
        return text, text

    def _match_endpoint(self, label: str, pattern: str) -> bool:
        plabel, pkey = self._forms(pattern)
        llabel, lkey = self._forms(label)
        return fnmatch.fnmatchcase(llabel, plabel) or fnmatch.fnmatchcase(lkey, pkey)

    def _hit(self, section: str, idx: int) -> None:
        self.used.add((section, idx))

    def endpoint(self, label: str) -> str | None:
        for i, e in enumerate(self.endpoints):
            if self._match_endpoint(label, e["endpoint"]):
                self._hit("endpoints", i)
                return e["reason"]
        return None

    def field(self, label: str, kind: str, name: str) -> str | None:
        for i, e in enumerate(self.fields):
            if not self._match_endpoint(label, e["endpoint"]):
                continue
            if not fnmatch.fnmatchcase(name, e["field"]):
                continue
            want = e.get("kind")
            if want and want != kind and not (want == "request" and kind in REQUEST_KINDS):
                continue
            self._hit("fields", i)
            return e["reason"]
        return None

    def page(self, rel: str, code: str) -> str | None:
        for i, e in enumerate(self.pages):
            if not fnmatch.fnmatchcase(rel, e["page"].removesuffix(".mdx").strip("/")):
                continue
            codes = e.get("codes")
            if codes and code not in codes:
                continue
            self._hit("pages", i)
            return e["reason"]
        return None

    def ws(self, name: str) -> str | None:
        for i, e in enumerate(self.websocket):
            if fnmatch.fnmatchcase(name, e["name"]):
                self._hit("websocket", i)
                return e["reason"]
        return None

    def unused(self) -> list[dict]:
        out = []
        for section in ("endpoints", "fields", "pages", "websocket"):
            for i, e in enumerate(getattr(self, section)):
                if (section, i) not in self.used:
                    out.append({"section": section, **e})
        return out


def load_allow(path: Path, explicit: bool) -> Allow:
    if not path.exists():
        if explicit:
            raise CoverageError(f"Allow-list file not found: {path}")
        return Allow({}, str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise CoverageError(f"{path} is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise CoverageError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CoverageError(f"{path} must contain a JSON object.")
    return Allow(data, str(path))


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #


def pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 100.0


def analyse(doc: dict, root: Path, allow: Allow) -> dict:
    spec = Spec(doc)
    ops = spec.operations()
    if not ops:
        # An empty or reshaped schema must not read as "everything documented".
        raise CoverageError("The schema has no operations under 'paths'; refusing to report on it.")
    pages = discover_pages(root)
    nav_entries = load_navigation(root)
    nav_set = set(nav_entries)
    schema_keys = {entry["key"] for entry in ops.values()}

    # endpoint key -> pages that declare it
    by_key: dict[str, list[str]] = defaultdict(list)
    for rel, page in pages.items():
        page.bind(schema_keys)
        for key in page.declared:
            by_key[key].append(rel)

    issues: list[dict] = []
    ignored: list[dict] = []

    def record(code: str, subject: str, reason: str | None, **extra: Any) -> None:
        item = {"code": code, "subject": subject, **extra}
        if reason is not None:
            item["reason"] = reason
            ignored.append(item)
        else:
            issues.append(item)

    # --- endpoints and fields ------------------------------------------------ #
    ep_total = len(ops)
    ep_documented = ep_in_nav = ep_ignored_undoc = 0
    f_total = f_documented = f_ignored = 0
    f_total_doc_eps = f_documented_doc_eps = 0
    endpoint_rows = []

    for label in sorted(ops):
        entry = ops[label]
        doc_pages = sorted(by_key.get(entry["key"], []))
        fields = schema_fields(spec, entry)
        f_total += len(fields)

        row = {
            "endpoint": label,
            "pages": doc_pages,
            "documented": bool(doc_pages),
            "in_navigation": any(p in nav_set for p in doc_pages),
            "fields_total": len(fields),
            "fields_documented": 0,
            "missing_fields": [],
        }

        if not doc_pages:
            reason = allow.endpoint(label)
            if reason is not None:
                ep_ignored_undoc += 1
                f_ignored += len(fields)
            record(
                "MISSING_PAGE", label, reason,
                operation_id=entry["op"].get("operationId"),
                summary=entry["op"].get("summary"),
            )
            endpoint_rows.append(row)
            continue

        ep_documented += 1
        if row["in_navigation"]:
            ep_in_nav += 1
        f_total_doc_eps += len(fields)
        # Field checks read the api-reference page when there is one; guides that
        # only show an example call must not loosen the check for the reference.
        field_pages = [p for p in doc_pages if p.startswith(API_PAGE_PREFIX)] or doc_pages
        views = [(pages[p], pages[p].view(entry["key"])) for p in field_pages]
        no_body = any(v.no_body for _, v in views)
        missing: list[tuple[str, str]] = []
        documented_here = 0
        for kind, name in fields:
            if kind == "body" and no_body:
                # The page states there is no request body; the schema field is a serializer artifact.
                documented_here += 1
                continue
            if kind == "path":
                # The URL written on the page documents a path parameter, whatever the page calls it.
                idx = path_param_index(entry["path"], name)
                if idx is not None and any(idx in pg.placeholders_for(entry["key"]) for pg, _ in views):
                    documented_here += 1
                    continue
            # Response objects are often described once and shared by several endpoints, so a
            # response field counts anywhere on the page. A request field must be in its own section.
            if any((pg.whole if kind == "response" else v).mentions(kind, name) for pg, v in views):
                documented_here += 1
            else:
                missing.append((kind, name))
        f_documented += documented_here
        f_documented_doc_eps += documented_here
        row["fields_documented"] = documented_here
        for kind, name in missing:
            reason = allow.endpoint(label) or allow.field(label, kind, name)
            if reason is not None:
                f_ignored += 1
            record("MISSING_FIELD", f"{label} {kind}:{name}", reason,
                   endpoint=label, kind=kind, field=name, pages=field_pages)
            row["missing_fields"].append({"kind": kind, "field": name, "ignored": reason is not None})
        endpoint_rows.append(row)

    # --- pages: navigation, orphans ------------------------------------------ #
    for rel in sorted(pages):
        page = pages[rel]
        if rel not in nav_set:
            record("NOT_IN_NAVIGATION", rel, allow.page(rel, "NOT_IN_NAVIGATION"),
                   page=rel + ".mdx", declares=sorted(page.declared.values()))
        if rel.startswith(API_PAGE_PREFIX) and not rel.startswith(NON_REST_PAGE_PREFIXES):
            known = [k for k in page.declared if k in schema_keys]
            unknown = [page.declared[k] for k in page.declared if k not in schema_keys]
            if not known:
                why = ("endpoint not in the schema: " + ", ".join(unknown)) if unknown \
                    else "no endpoint declared (no Endpoint code fence, heading, table row or api: line)"
                record("ORPHAN_PAGE", rel, allow.page(rel, "ORPHAN_PAGE"),
                       page=rel + ".mdx", detail=why)
            elif unknown:
                record("ORPHAN_ENDPOINT_REF", rel, allow.page(rel, "ORPHAN_ENDPOINT_REF"),
                       page=rel + ".mdx", detail="endpoint not in the schema: " + ", ".join(unknown))

    counts_nav: dict[str, int] = defaultdict(int)
    for e in nav_entries:
        counts_nav[e] += 1
    for entry_name, n in sorted(counts_nav.items()):
        if n > 1:
            record("DUPLICATE_NAV_ENTRY", entry_name, allow.page(entry_name, "DUPLICATE_NAV_ENTRY"),
                   page=entry_name + ".mdx", times=n)
        if entry_name not in pages:
            record("NAV_ENTRY_NO_FILE", entry_name, allow.page(entry_name, "NAV_ENTRY_NO_FILE"),
                   page=entry_name + ".mdx")

    # --- websocket tag -------------------------------------------------------- #
    ws = websocket_catalog(doc)
    ws_text = "\n".join(p.text for rel, p in pages.items() if rel.startswith(WEBSOCKET_PAGE_PREFIX))
    ws_total = len(ws["channels"]) + len(ws["events"])
    ws_documented = 0
    ws_missing = []
    for code, kind in (("MISSING_WS_CHANNEL", "channels"), ("MISSING_WS_EVENT", "events")):
        for name in ws[kind]:
            if re.search(r"(?<![\w\-])" + re.escape(name) + r"(?![\w\-])", ws_text):
                ws_documented += 1
            else:
                record(code, name, allow.ws(name))
                ws_missing.append(name)

    # --- coverage numbers ----------------------------------------------------- #
    ep_denominator = ep_total - ep_ignored_undoc
    f_denominator = f_total - f_ignored
    counts = {code: sum(1 for i in issues if i["code"] == code) for code in CODES}
    result = {
        "schema": {
            "title": (doc.get("info") or {}).get("title"),
            "version": (doc.get("info") or {}).get("version"),
        },
        "coverage": {
            "endpoints": {
                "total": ep_total,
                "documented": ep_documented,
                "in_navigation": ep_in_nav,
                "ignored_undocumented": ep_ignored_undoc,
                "percent": pct(ep_documented, ep_total),
                "percent_excluding_ignored": pct(ep_documented, ep_denominator),
            },
            "fields": {
                "total": f_total,
                "documented": f_documented,
                "ignored_undocumented": f_ignored,
                "percent": pct(f_documented, f_total),
                "percent_excluding_ignored": pct(f_documented, f_denominator),
                "total_in_documented_endpoints": f_total_doc_eps,
                "documented_in_documented_endpoints": f_documented_doc_eps,
                "percent_in_documented_endpoints": pct(f_documented_doc_eps, f_total_doc_eps),
            },
            "websocket": {
                "total": ws_total,
                "documented": ws_documented,
                "percent": pct(ws_documented, ws_total),
            },
        },
        "counts": {
            "pages": len(pages),
            "navigation_entries": len(nav_entries),
            "issues_total": len(issues),
            "ignored_total": len(ignored),
            **counts,
        },
        "issues": issues,
        "ignored": ignored,
        "unused_allow_list_entries": allow.unused(),
        "endpoints": endpoint_rows,
    }
    return result


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

TITLES = {
    "MISSING_PAGE": "Endpoints with no docs page",
    "NOT_IN_NAVIGATION": "Pages missing from docs.json",
    "MISSING_FIELD": "Parameters and fields not mentioned on the page",
    "ORPHAN_PAGE": "API pages whose endpoint is not in the schema",
    "ORPHAN_ENDPOINT_REF": "Pages that document an endpoint the schema does not have",
    "DUPLICATE_NAV_ENTRY": "Duplicate docs.json entries",
    "NAV_ENTRY_NO_FILE": "docs.json entries with no file",
    "MISSING_WS_CHANNEL": "Websocket channels the docs never mention",
    "MISSING_WS_EVENT": "Websocket events the docs never mention",
}


def group_issues(result: dict) -> dict[str, list[str]]:
    """code -> list of human lines (missing fields grouped per endpoint)."""
    out: dict[str, list[str]] = {c: [] for c in CODES}
    fields_by_ep: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    ep_pages: dict[str, list[str]] = {}
    for item in result["issues"]:
        code = item["code"]
        if code == "MISSING_FIELD":
            side = "response" if item["kind"] == "response" else "request"
            fields_by_ep[item["endpoint"]][side].append(
                item["field"] if item["kind"] in ("response", "body", "query") else f'{item["field"]} ({item["kind"]})'
            )
            ep_pages[item["endpoint"]] = item["pages"]
        elif code == "MISSING_PAGE":
            extra = f'  [{item["summary"]}]' if item.get("summary") else ""
            out[code].append(f'{item["subject"]}{extra}')
        elif code == "NOT_IN_NAVIGATION":
            out[code].append(item["page"])
        elif code in ("ORPHAN_PAGE", "ORPHAN_ENDPOINT_REF"):
            out[code].append(f'{item["page"]}: {item["detail"]}')
        elif code == "DUPLICATE_NAV_ENTRY":
            out[code].append(f'{item["page"]} (listed {item["times"]} times)')
        elif code == "NAV_ENTRY_NO_FILE":
            out[code].append(item["page"])
        else:
            out[code].append(item["subject"])
    for ep in sorted(fields_by_ep):
        parts = []
        for side in ("request", "response"):
            if fields_by_ep[ep].get(side):
                parts.append(f'{side}: ' + ", ".join(sorted(fields_by_ep[ep][side])))
        pages = ", ".join(p + ".mdx" for p in ep_pages[ep])
        out["MISSING_FIELD"].append(f"{ep}  ({pages})\n      " + "\n      ".join(parts))
    return out


def render_text(result: dict, source: str) -> str:
    cov = result["coverage"]
    c = result["counts"]
    ep, fl, ws = cov["endpoints"], cov["fields"], cov["websocket"]
    lines = [
        "Futuur docs coverage",
        f"  schema: {source}  ({result['schema']['title']} {result['schema']['version']})",
        "",
        f"  Endpoints   {ep['documented']}/{ep['total']} documented ({ep['percent']}%), "
        f"{ep['in_navigation']} reachable from docs.json",
        f"  Fields      {fl['documented']}/{fl['total']} documented ({fl['percent']}%); "
        f"{fl['documented_in_documented_endpoints']}/{fl['total_in_documented_endpoints']} "
        f"({fl['percent_in_documented_endpoints']}%) on pages that exist",
        f"  Websocket   {ws['documented']}/{ws['total']} channels and events mentioned ({ws['percent']}%)",
        f"  Allow-listed (not counted as drift): {c['ignored_total']}",
        f"  Drift found: {c['issues_total']}",
        "",
    ]
    grouped = group_issues(result)
    for code in CODES:
        entries = grouped[code]
        if not entries:
            continue
        lines.append(f"{code}: {TITLES[code]} ({len(entries)})")
        for e in entries:
            lines.append(f"  - {e}")
        lines.append("")
    if result["unused_allow_list_entries"]:
        lines.append(f"Unused allow-list entries ({len(result['unused_allow_list_entries'])}): remove them if the gap is closed.")
        for e in result["unused_allow_list_entries"]:
            key = e.get("endpoint") or e.get("page") or e.get("name")
            lines.append(f"  - {e['section']}: {key} {e.get('field', '')}".rstrip())
        lines.append("")
    if c["issues_total"] == 0:
        lines.append("No drift found.")
    return "\n".join(lines)


def md_code(text: str) -> str:
    """Inline-code a value from the schema or docs; never let it render as markup or a mention."""
    return "`" + text.replace("`", "'").replace("\n", " ") + "`"


def render_markdown(result: dict, source: str, limit: int = 60000) -> str:
    cov = result["coverage"]
    ep, fl, ws = cov["endpoints"], cov["fields"], cov["websocket"]
    c = result["counts"]
    lines = [
        "## Docs coverage",
        "",
        f"Schema: {md_code(source)} ({md_code(str(result['schema']['version']))})",
        "",
        "| Measure | Documented | Total | Coverage |",
        "| --- | ---: | ---: | ---: |",
        f"| Endpoints | {ep['documented']} | {ep['total']} | {ep['percent']}% |",
        f"| Request parameters and response fields | {fl['documented']} | {fl['total']} | {fl['percent']}% |",
        f"| Websocket channels and events | {ws['documented']} | {ws['total']} | {ws['percent']}% |",
        "",
        f"Drift items: **{c['issues_total']}**. Allow-listed: {c['ignored_total']}.",
        "",
    ]
    grouped = group_issues(result)
    for code in CODES:
        entries = grouped[code]
        if not entries:
            continue
        lines.append(f"### {TITLES[code]} ({len(entries)})")
        lines.append("")
        for e in entries:
            first, *rest = e.split("\n")
            lines.append(f"- {md_code(first.strip())}")
            for r in rest:
                lines.append(f"  - {md_code(r.strip())}")
        lines.append("")
    if result["unused_allow_list_entries"]:
        lines.append(f"### Unused allow-list entries ({len(result['unused_allow_list_entries'])})")
        lines.append("")
        for e in result["unused_allow_list_entries"]:
            key = e.get("endpoint") or e.get("page") or e.get("name")
            lines.append(f"- {md_code(e['section'] + ': ' + str(key))}")
        lines.append("")
    if c["issues_total"] == 0:
        lines.append("No drift found.")
    text = "\n".join(lines)
    if len(text) > limit:
        text = text[:limit].rsplit("\n", 1)[0] + "\n\n_Output truncated. Run `python scripts/docs_coverage.py` for the full list._"
    return text


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Report drift between the public Futuur OpenAPI schema and the docs.",
    )
    src = p.add_mutually_exclusive_group()
    src.add_argument("--schema-url", default=DEFAULT_SCHEMA_URL,
                     help=f"Schema URL (GET only). Default: {DEFAULT_SCHEMA_URL}")
    src.add_argument("--schema-file", type=Path, help="Read the schema from a local JSON file (offline run).")
    p.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1],
                   help="Docs repository root (default: parent of scripts/).")
    p.add_argument("--ignore", type=Path, default=None,
                   help=f"Allow-list JSON (default: {DEFAULT_IGNORE_FILE.name} next to this script).")
    p.add_argument("--json", type=Path, dest="json_out", help="Write the machine-readable report here.")
    p.add_argument("--markdown", type=Path, dest="md_out", help="Write a markdown summary here.")
    p.add_argument("--report-only", action="store_true", help="Always exit 0 when the check ran.")
    p.add_argument("--timeout", type=int, default=30, help="Network timeout in seconds (default 30).")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    try:
        root = args.repo_root.resolve()
        if args.schema_file:
            doc = load_schema_file(args.schema_file)
            source = str(args.schema_file)
        else:
            doc = fetch_schema(args.schema_url, args.timeout)
            source = args.schema_url
        ignore_path = args.ignore or DEFAULT_IGNORE_FILE
        allow = load_allow(ignore_path, explicit=args.ignore is not None)
        result = analyse(doc, root, allow)
    except CoverageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception:  # a bug or an unexpected schema shape must not look like "drift found" (exit 1)
        traceback.print_exc()
        print("error: the check crashed, see the traceback above.", file=sys.stderr)
        return 2

    print(render_text(result, source))
    try:
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps({"source": source, **result}, indent=2) + "\n", encoding="utf-8")
        if args.md_out:
            args.md_out.parent.mkdir(parents=True, exist_ok=True)
            args.md_out.write_text(render_markdown(result, source) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write output: {exc}", file=sys.stderr)
        return 2
    if result["counts"]["issues_total"] and not args.report_only:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
