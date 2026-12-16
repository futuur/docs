"""Offline proof that the published signing examples produce signatures the backend accepts.

Nothing here touches the network beyond 127.0.0.1, a database, or a real key. Every key is
generated in the test and thrown away.

What is real and what is a stand-in:

- REAL: ``verify_intent_signature``, ``OrderIntentPayload``, ``build_intent_message``, ``_domain``,
  ``_types``, ``price_to_raw`` and ``shares_to_raw`` from ``finance/settlement/order_auth.py`` of a
  ``futuur/core`` checkout, and ``intent_struct_hash`` / ``intent_signing_digest`` from
  ``finance/settlement/intent_eip712.py``. They are imported from ``--core-path`` unchanged. Only
  the imports that need Django models (``SafeWallet``, the request timer, the ``contrib.magic``
  package) are replaced, so no settings file and no database are loaded. ``normalize_address`` is
  the real one from ``contrib/magic/siwe.py`` when that file imports on its own.
- STAND-IN: the HTTP API. A local server answers ``POST /v2.0/orders/signing-context/``,
  ``POST /v2.0/orders/`` and ``GET /v2.0/me/session-delegations/active/``. Trading keys are a set of
  addresses held by the stand-in: a signature the owner check refuses is accepted when the real
  ``recover_intent_signer`` returns one of them, which is the rule of ``apply_onchain_create`` without
  the session limits. It builds the typed data with the real functions above and rebuilds the
  intent from the create request the way ``_apply_onchain_create`` does, then calls the real
  verifier. Its HMAC check, nonce counter and ``maxUsdcRaw`` (price x shares, no book, no fee) are
  re-implemented here from the docs.

Run:

    python scripts/signed_orders/test_signed_orders.py --core-path ../core --js-dir /path/with/node_modules

``--js-dir`` is a folder where ``npm install viem ethers`` was run. ``--rust-bin`` is the binary
of ``cargo build --release`` in ``scripts/signed_orders/rust``. Without them the JavaScript and
Rust checks are skipped and the run says so.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
GUIDE = REPO / 'guides' / 'move-bot-to-signed-orders.mdx'
CHAIN_ID = 8453
SAFE_ADDRESS = '0x000000000000000000000000000000000000dEaD'
POOL_ADDRESS = '0x000000000000000000000000000000000000bEEF'
HMAC_PUBLIC = 'a' * 40
HMAC_PRIVATE = 'b' * 40

# The fixed message published in the guide ("Check your hash").
VECTOR_MESSAGE = {
    'orderId': 0,
    'chainId': 8453,
    'safeAddress': '0x000000000000000000000000000000000000dEaD',
    'marketId': 3801,
    'side': 'bid',
    'position': 'long',
    'priceRaw': 42,
    'sharesRaw': 300,
    'maxUsdcRaw': 1296540,
    'nonce': 17,
    'expiry': 1799539200,
}


def load_backend(core_path: Path):
    """Import the backend's order_auth and intent_eip712 without Django models or settings."""
    sys.path.insert(0, str(core_path))

    def stub(name, **attrs):
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        sys.modules[name] = module
        return module

    normalize_address = None
    siwe = core_path / 'contrib' / 'magic' / 'siwe.py'
    try:
        spec = importlib.util.spec_from_file_location('_futuur_siwe', siwe)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        normalize_address = module.normalize_address
        real_normalize = True
    except Exception:
        real_normalize = False

        def normalize_address(address):
            return (address or '').strip().lower()

    class _Stage:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    stub('contrib.magic', normalize_address=normalize_address, __path__=[])
    stub('contrib.request_timing', stage=lambda *a, **k: _Stage())
    stub('finance.models', __path__=[])
    stub('finance.models.safe_wallet', SafeWallet=object)

    order_auth = importlib.import_module('finance.settlement.order_auth')
    intent_eip712 = importlib.import_module('finance.settlement.intent_eip712')
    for module in (order_auth, intent_eip712):
        assert Path(module.__file__).resolve().is_relative_to(core_path.resolve()), module.__file__
    return order_auth, intent_eip712, real_normalize


class MockApi:
    """Stand-in for the two endpoints. Verifies with the backend's own function."""

    def __init__(self, order_auth, owner_address):
        self.auth = order_auth
        self.owner_address = owner_address
        self.nonce = 17
        self.stale_once = False
        self.created = []
        self.refused = []
        self.trading_keys = set()   # lowercase addresses of live trading keys of this Safe
        self.dead_keys = {}         # lowercase address -> session_revoked / session_expired

    # --- HMAC, as documented on /authentication ---
    def active_delegation(self, query):
        address = query.get('session_key', '').lower()
        if query.get('currency') == 'OOM' and address in self.trading_keys:
            return 200, {'id': 42, 'session_key': query['session_key'], 'purpose': 'api', 'label': '',
                         'expiry': int(time.time()) + 86400 * 180, 'status': 'active'}
        return 204, None

    def check_hmac(self, headers, body):
        timestamp = headers.get('Timestamp', '')
        if headers.get('Key') != HMAC_PUBLIC or not timestamp.isdigit():
            return False
        if abs(int(timestamp) - time.time()) > 300:
            return False
        params = {**{k: str(v) for k, v in body.items()}, 'Key': HMAC_PUBLIC, 'Timestamp': timestamp}
        message = urlencode(sorted(params.items()))
        digest = hmac.new(HMAC_PRIVATE.encode(), message.encode(), hashlib.sha512).hexdigest()
        return hmac.compare_digest(digest, headers.get('HMAC', ''))

    def payload(self, body, *, nonce, expiry, max_usdc_raw):
        auth = self.auth
        return auth.OrderIntentPayload(
            chain_id=int(body.get('chain_id') or CHAIN_ID),
            safe_address=SAFE_ADDRESS,
            market_id=int(body['market']),
            side=body['side'],
            position=body['position'],
            price_raw=auth.price_to_raw(Decimal(body['price'])),
            shares_raw=auth.shares_to_raw(Decimal(body['shares'])),
            max_usdc_raw=int(max_usdc_raw),
            nonce=int(nonce),
            expiry=int(expiry),
        )

    def signing_context(self, body):
        auth = self.auth
        max_usdc_raw = 0
        if body['side'] == 'bid':
            max_usdc_raw = int(Decimal(body['price']) * Decimal(body['shares']) * 10 ** 6)
        payload = self.payload(
            body, nonce=self.nonce, expiry=int(time.time()) + 86400 * 30, max_usdc_raw=max_usdc_raw,
        )
        # Same keys and value types as order_auth._signing_context_for_order returns.
        return 200, {
            'chainId': payload.chain_id,
            'safeAddress': SAFE_ADDRESS,
            'ownerAddress': self.owner_address,
            'poolAddress': POOL_ADDRESS,
            'currency': body['currency'],
            'usdcToken': POOL_ADDRESS,
            'collateralToken': POOL_ADDRESS,
            'nonce': payload.nonce,
            'nonceReserved': False,
            'nonceExpiresAt': None,
            'expiry': payload.expiry,
            'maxUsdcRaw': str(max_usdc_raw),
            'allowanceRaw': str(10 ** 12),
            'needsApproval': False,
            'eip712': {
                'domain': auth._domain(payload.chain_id),
                'types': auth._types(),
                'primaryType': auth.INTENT_TYPE,
                'message': auth.build_intent_message(payload),
            },
        }

    @staticmethod
    def error(message, code=None):
        errors = [{'code': 'invalid', 'detail': message, 'attr': 'detail'}]
        if code:
            errors.append({'code': 'invalid', 'detail': code, 'attr': 'code'})
        return 400, {'type': 'validation_error', 'errors': errors}

    def create(self, body):
        if not body.get('order_intent_signature'):
            return self.error('order_intent_signature is required for on-chain limit orders.',
                              'order_intent_signature_required')
        if body.get('order_intent_expiry') is None:
            return self.error('order_intent_expiry is required for on-chain limit orders '
                              '(pass expiry from signing context).')
        if self.stale_once:
            self.stale_once = False
            self.nonce += 1  # another order took the nonce
        nonce = int(body.get('order_intent_nonce', self.nonce))
        if nonce != self.nonce:
            self.refused.append('order_intent_nonce_stale')
            return self.error('The order intent was signed with a nonce that another order on this Safe '
                              'already used.', 'order_intent_nonce_stale')
        payload = self.payload(
            body, nonce=nonce, expiry=body['order_intent_expiry'], max_usdc_raw=body.get('max_usdc_raw') or 0,
        )
        try:
            # The backend's own check, the one _apply_onchain_create calls.
            self.auth.verify_intent_signature(
                signature=body['order_intent_signature'],
                payload=payload,
                expected_owner_address=self.owner_address,
            )
        except ValueError as exc:
            # Not the owner: a trading key of this Safe is accepted, found by the recovered address.
            try:
                recovered = self.auth.recover_intent_signer(
                    signature=body['order_intent_signature'], payload=payload).lower()
            except Exception:
                recovered = None
            if recovered in self.dead_keys:
                self.refused.append(self.dead_keys[recovered])
                return self.error('This session is over. Sign the order with your wallet.',
                                  self.dead_keys[recovered])
            if recovered not in self.trading_keys:
                self.refused.append(str(exc))
                return self.error(str(exc))
        self.nonce += 1
        self.created.append(body)
        return 201, {'id': 1000 + len(self.created), 'status': 'processing', 'settlement_status': 'ready',
                     'settlement_mode': 'onchain', 'chain_id': payload.chain_id}

    def serve(self):
        api = self

        class Handler(BaseHTTPRequestHandler):
            # Keep-alive, so a client that reuses its connection (Node fetch) never meets a closed socket.
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                from urllib.parse import parse_qsl, urlsplit
                url = urlsplit(self.path)
                query = dict(parse_qsl(url.query))
                if not api.check_hmac(self.headers, query):
                    status, data = 401, {'type': 'client_error', 'errors': []}
                elif url.path == '/v2.0/me/session-delegations/active/':
                    status, data = api.active_delegation(query)
                else:
                    status, data = 404, {}
                out = b'' if data is None else json.dumps(data).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                body = json.loads(raw or b'{}')
                if not api.check_hmac(self.headers, body):
                    status, data = 401, {'type': 'client_error', 'errors': [
                        {'code': 'authentication_failed', 'detail': 'Incorrect authentication credentials.',
                         'attr': None}]}
                elif self.path == '/v2.0/orders/signing-context/':
                    status, data = api.signing_context(body)
                elif self.path == '/v2.0/orders/':
                    status, data = api.create(body)
                else:
                    status, data = 404, {}
                out = json.dumps(data).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server


RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")


def skip(name, why):
    RESULTS.append((name, None))
    print(f'SKIP  {name}  {why}')


def run(cmd, env, cwd=None):
    return subprocess.run(cmd, env={**os.environ, **env}, cwd=cwd, capture_output=True, text=True, timeout=120)


def guide_blocks():
    """Code fences of the guide, keyed by the file name in the fence title."""
    if not GUIDE.exists():
        return None
    text = GUIDE.read_text(encoding='utf-8')
    return {m.group(1): m.group(2) for m in re.finditer(r'```\w+ ([\w.]+)\n(.*?)\n```', text, re.S)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--core-path', required=True, type=Path, help='a futuur/core checkout')
    parser.add_argument('--js-dir', type=Path, help='folder with node_modules holding viem and ethers')
    parser.add_argument('--rust-bin', type=Path, help='binary built from scripts/signed_orders/rust')
    args = parser.parse_args()

    from eth_account import Account
    from eth_account.messages import encode_typed_data

    order_auth, intent_eip712, real_normalize = load_backend(args.core_path.resolve())
    print(f'backend verifier: {order_auth.__file__}')
    print(f'normalize_address: {"backend contrib/magic/siwe.py" if real_normalize else "re-implemented (lowercase)"}')

    owner = Account.create()       # throwaway
    stranger = Account.create()    # throwaway
    trading = Account.create()     # throwaway: a live API trading key of the Safe
    retired = Account.create()     # throwaway: a trading key that has expired

    def key_env(account):
        return {'FUTUUR_ORDER_SIGNING_KEY': '0x' + account.key.hex().removeprefix('0x')}
    api = MockApi(order_auth, owner.address)
    api.trading_keys.add(trading.address.lower())
    api.dead_keys[retired.address.lower()] = 'session_expired'
    server = api.serve()
    base = f'http://127.0.0.1:{server.server_port}/v2.0'
    env = {
        'FUTUUR_API_BASE': base,
        'FUTUUR_PUBLIC_KEY': HMAC_PUBLIC,
        'FUTUUR_PRIVATE_KEY': HMAC_PRIVATE,
        **key_env(owner),
        'FUTUUR_MARKET_ID': '3801',
        'FUTUUR_PRICE': '0.45',
    }

    # 1. The Python example, unmodified, end to end.
    before = len(api.created)
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], env)
    check('python example: backend verifier accepts the order', result.returncode == 0
          and len(api.created) == before + 1, result.stderr.strip()[-300:])

    # 2. Same, when another order takes the nonce first: the example must sign again.
    api.stale_once = True
    before = len(api.created)
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], env)
    check('python example: signs again after order_intent_nonce_stale', result.returncode == 0
          and len(api.created) == before + 1 and 'order_intent_nonce_stale' in api.refused,
          result.stderr.strip()[-300:])

    # 3. An API trading key, the path of an email or Google account: accepted, and named at startup.
    before = len(api.created)
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], {**env, **key_env(trading)})
    check('python example: an API trading key signs the order', result.returncode == 0
          and len(api.created) == before + 1 and 'API trading key, expires at' in result.stdout,
          result.stderr.strip()[-300:])
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], env)
    check('python example: names the owner wallet key at startup', 'signing with: owner wallet key' in result.stdout)

    # 3b. A key that is neither: the example stops before any order and says where to create a key.
    before = len(api.created) + len(api.refused)
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], {**env, **key_env(stranger)})
    check('python example: stops on a key that is neither a trading key nor the owner', result.returncode != 0
          and 'not a live trading key' in result.stderr and 'futuur.com/a/settings/api' in result.stderr
          and len(api.created) + len(api.refused) == before)

    # 3c. A trading key that expired after startup: the create is refused and the example says so.
    api.trading_keys.add(retired.address.lower())   # the startup check still sees it
    result = run([sys.executable, str(HERE / 'place_signed_order.py')], {**env, **key_env(retired)})
    api.trading_keys.discard(retired.address.lower())
    check('python example: reports session_expired as a finished key', result.returncode != 0
          and 'session_expired: this trading key no longer works' in result.stderr)

    # 4. Direct calls to the backend verifier: wrong signer and altered order are refused.
    _, context = api.signing_context({'market': '3801', 'side': 'bid', 'position': 'long', 'price': '0.42',
                                      'shares': '3', 'currency': 'OOM'})
    context = json.loads(json.dumps(context))  # as it arrives over HTTP
    eip712 = context['eip712']
    full = {'types': {'EIP712Domain': [
        {'name': 'name', 'type': 'string'}, {'name': 'version', 'type': 'string'},
        {'name': 'chainId', 'type': 'uint256'}, {'name': 'verifyingContract', 'type': 'address'}],
        **eip712['types']}, 'primaryType': eip712['primaryType'], 'domain': eip712['domain'],
        'message': eip712['message']}
    signable = encode_typed_data(full_message=full)
    payload = api.payload({'market': '3801', 'side': 'bid', 'position': 'long', 'price': '0.42', 'shares': '3'},
                          nonce=context['nonce'], expiry=context['expiry'], max_usdc_raw=context['maxUsdcRaw'])

    def accepted(signature, payload=payload):
        try:
            order_auth.verify_intent_signature(
                signature=signature, payload=payload, expected_owner_address=owner.address)
            return True
        except ValueError:
            return False

    good = owner.sign_message(signable).signature
    good_hex = '0x' + good.hex().removeprefix('0x')
    check('backend verifier: accepts the owner signature', accepted(good_hex))
    check('backend verifier: refuses another key', not accepted(
        '0x' + stranger.sign_message(signable).signature.hex().removeprefix('0x')))
    from dataclasses import replace
    check('backend verifier: refuses a changed price', not accepted(good_hex, replace(payload, price_raw=43)))
    check('backend verifier: refuses a changed nonce', not accepted(good_hex, replace(payload, nonce=payload.nonce + 1)))
    check('backend verifier: refuses a changed maxUsdcRaw',
          not accepted(good_hex, replace(payload, max_usdc_raw=payload.max_usdc_raw + 1)))
    # Libraries that return the recovery byte as 0 or 1 (Go's crypto.Sign) instead of 27 or 28.
    low_v = '0x' + (good[:64] + bytes([good[64] - 27])).hex()
    check('backend verifier: accepts recovery byte 0/1', accepted(low_v))
    # The shorthand the older pages show: typed data without EIP712Domain in types.
    try:
        short = '0x' + owner.sign_typed_data(full_message=eip712).signature.hex().removeprefix('0x')
        check('eth_account shorthand sign_typed_data(full_message=eip712) is accepted', accepted(short))
    except Exception as exc:
        check('eth_account shorthand sign_typed_data(full_message=eip712) is accepted', False, repr(exc))

    # 5. The published hash vector equals the backend's hand-rolled digest.
    struct_hash = intent_eip712.intent_struct_hash(
        order_id=0, chain_id=8453, safe_address=VECTOR_MESSAGE['safeAddress'], market_id=3801, side='bid',
        position='long', price_raw=42, shares_raw=300, max_usdc_raw=1296540, nonce=17, expiry=1799539200)
    digest = '0x' + intent_eip712.intent_signing_digest(struct_hash, 8453).hex()
    domain_separator = '0x' + intent_eip712.domain_separator(8453).hex()
    print(f'vector domain separator: {domain_separator}')
    print(f'vector struct hash:      0x{struct_hash.hex()}')
    print(f'vector signing digest:   {digest}')
    blocks = guide_blocks()
    if blocks is None:
        skip('guide: hash vector and code blocks', 'guide page not written yet')
    else:
        text = GUIDE.read_text(encoding='utf-8')
        check('guide: publishes the backend signing digest', digest in text)
        check('guide: publishes the backend domain separator', domain_separator in text)
        for name in ('place_signed_order.py', 'place_signed_order.mjs'):
            source = (HERE / name).read_text(encoding='utf-8').rstrip('\n')
            check(f'guide: {name} block is the tested file', blocks.get(name) == source)
        ethers_source = (HERE / 'sign_intent_ethers.mjs').read_text(encoding='utf-8')
        snippet = ethers_source[ethers_source.index('export async function signIntent'):
                                ethers_source.index('const context =')].replace('export ', '').strip()
        check('guide: ethers snippet is the tested function', snippet in text)

    # 6. JavaScript.
    node = shutil.which('node')
    if not (node and args.js_dir and (args.js_dir / 'node_modules' / 'viem').exists()):
        for name in ('viem example', 'ethers signer', 'viem hash vector'):
            skip(f'javascript: {name}', 'no --js-dir with viem and ethers')
    else:
        work = Path(tempfile.mkdtemp(dir=args.js_dir))
        try:
            for name in ('place_signed_order.mjs', 'sign_intent_ethers.mjs'):
                shutil.copy(HERE / name, work / name)
            before = len(api.created)
            result = run([node, 'place_signed_order.mjs'], env, cwd=work)
            check('javascript example (viem): backend verifier accepts the order', result.returncode == 0
                  and len(api.created) == before + 1, result.stderr.strip()[-300:])
            api.stale_once = True
            before = len(api.created)
            result = run([node, 'place_signed_order.mjs'], env, cwd=work)
            check('javascript example (viem): signs again after order_intent_nonce_stale',
                  result.returncode == 0 and len(api.created) == before + 1, result.stderr.strip()[-300:])
            before = len(api.created)
            result = run([node, 'place_signed_order.mjs'], {**env, **key_env(trading)}, cwd=work)
            check('javascript example (viem): an API trading key signs the order', result.returncode == 0
                  and len(api.created) == before + 1 and 'API trading key, expires at' in result.stdout,
                  result.stderr.strip()[-300:])
            result = run([node, 'place_signed_order.mjs'], {**env, **key_env(stranger)}, cwd=work)
            check('javascript example (viem): stops on a key that is neither', result.returncode != 0
                  and 'not a live trading key' in result.stderr)
            api.trading_keys.add(retired.address.lower())
            result = run([node, 'place_signed_order.mjs'], {**env, **key_env(retired)}, cwd=work)
            api.trading_keys.discard(retired.address.lower())
            check('javascript example (viem): reports session_expired as a finished key', result.returncode != 0
                  and 'session_expired: this trading key no longer works' in result.stderr)

            (work / 'context.json').write_text(json.dumps(context))
            result = run([node, 'sign_intent_ethers.mjs', 'context.json'], env, cwd=work)
            check('javascript signer (ethers v6): backend verifier accepts the signature',
                  result.returncode == 0 and accepted(result.stdout.strip()),
                  f'rc={result.returncode} out={result.stdout.strip()[:140]!r} err={result.stderr.strip()[-300:]!r}')

            (work / 'vector.mjs').write_text(
                'import { hashTypedData } from "viem";\n'
                f'const message = {json.dumps(VECTOR_MESSAGE)};\n'
                f'const types = {json.dumps(order_auth._types())};\n'
                f'const domain = {json.dumps(order_auth._domain(8453))};\n'
                'console.log(hashTypedData({ domain, types, primaryType: "LimitOrderIntent", message }));\n')
            result = run([node, 'vector.mjs'], {}, cwd=work)
            check('javascript (viem): hash vector equals the backend digest', result.stdout.strip() == digest,
                  result.stderr.strip()[-300:])
        finally:
            shutil.rmtree(work, ignore_errors=True)

    # 7. Rust (alloy): the program hashes and signs the fixed message of the guide.
    if not (args.rust_bin and args.rust_bin.exists()):
        skip('rust (alloy): hash vector and signature', 'no --rust-bin')
    else:
        result = run([str(args.rust_bin)], {'FUTUUR_ORDER_SIGNING_KEY': env['FUTUUR_ORDER_SIGNING_KEY']})
        lines = result.stdout.split()
        check('rust (alloy): hash vector equals the backend digest', lines[:1] == [digest])
        vector_payload = order_auth.OrderIntentPayload(
            chain_id=8453, safe_address=VECTOR_MESSAGE['safeAddress'], market_id=3801, side='bid',
            position='long', price_raw=42, shares_raw=300, max_usdc_raw=1296540, nonce=17, expiry=1799539200)
        check('rust (alloy): backend verifier accepts the signature',
              len(lines) == 2 and accepted(lines[1], vector_payload))
        if blocks is not None:
            source = (HERE / 'rust' / 'src' / 'main.rs').read_text(encoding='utf-8').rstrip('\n')
            check('guide: main.rs block is the tested file', blocks.get('main.rs') == source)

    server.shutdown()
    failed = [name for name, ok in RESULTS if ok is False]
    skipped = [name for name, ok in RESULTS if ok is None]
    print(f'\n{len(RESULTS) - len(failed) - len(skipped)} passed, {len(failed)} failed, {len(skipped)} skipped')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
