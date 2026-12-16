"""Place one signed limit order on Futuur. Play money (OOM) by default."""
import hashlib
import hmac
import os
import time
from urllib.parse import urlencode

import requests
from eth_account import Account
from eth_account.messages import encode_typed_data

BASE = os.environ.get("FUTUUR_API_BASE", "https://api.futuur.com/v2.0")
PUBLIC_KEY = os.environ["FUTUUR_PUBLIC_KEY"]    # HMAC public key
PRIVATE_KEY = os.environ["FUTUUR_PRIVATE_KEY"]  # HMAC private key
# The key that signs orders: an API trading key (any login) or the owner wallet key (wallet logins).
signer = Account.from_key(os.environ["FUTUUR_ORDER_SIGNING_KEY"])
SETTINGS_URL = "https://futuur.com/a/settings/api"

# Codes that mean "fetch a new signing context and sign again".
RETRYABLE = {"order_intent_nonce_stale", "max_usdc_raw_too_low", "order_intent_expired"}
# Codes that mean "this trading key is finished": a person must create a new one.
KEY_DEAD = {"session_revoked", "session_expired"}


def request(method, path, values):
    """HMAC-signed request. Every value is a string. GET sends them in the query, POST in the body."""
    timestamp = str(int(time.time()))
    params = {**values, "Key": PUBLIC_KEY, "Timestamp": timestamp}
    message = urlencode(sorted(params.items()))
    digest = hmac.new(PRIVATE_KEY.encode(), message.encode(), hashlib.sha512).hexdigest()
    headers = {"Key": PUBLIC_KEY, "Timestamp": timestamp, "HMAC": digest}
    sent = {"params": values} if method == "GET" else {"json": values}
    return requests.request(method, f"{BASE}{path}", headers=headers, timeout=60, **sent)


def post(path, body):
    return request("POST", path, body)


def error_code(response):
    """The code of an on-chain 400: the entry with attr == "code"."""
    try:
        errors = response.json().get("errors", [])
    except ValueError:
        return None
    return next((e["detail"] for e in errors if e.get("attr") == "code"), None)


def check_signer(context, currency):
    """Say which key FUTUUR_ORDER_SIGNING_KEY is, or stop. Run it once, before the first order."""
    if context["ownerAddress"].lower() == signer.address.lower():
        return "owner wallet key"
    # Not the owner wallet, so it must be a live API trading key of this account for this currency.
    response = request("GET", "/me/session-delegations/active/",
                       {"currency": currency, "session_key": signer.address})
    if response.status_code == 200:
        return f"API trading key, expires at {response.json()['expiry']} (Unix seconds)"
    if response.status_code != 204:  # 401: check the HMAC key pair. 404: trading keys are off on this host.
        raise SystemExit(f"session-delegations/active: {response.status_code} {response.text}")
    raise SystemExit(
        f"FUTUUR_ORDER_SIGNING_KEY (address {signer.address}) is not a live trading key of this account "
        f"for {currency}, and it is not the owner wallet. Create a trading key for {currency} at "
        f"{SETTINGS_URL} and store its private key in FUTUUR_ORDER_SIGNING_KEY."
    )


def sign_intent(context):
    """Sign the LimitOrderIntent of a signing context. Returns a 0x hex signature."""
    eip712 = context["eip712"]
    if eip712["domain"]["name"] != "FutuurLimitOrder" or eip712["primaryType"] != "LimitOrderIntent":
        raise SystemExit("Unexpected data to sign.")
    typed_data = {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            **eip712["types"],
        },
        "primaryType": eip712["primaryType"],
        "domain": eip712["domain"],
        "message": eip712["message"],
    }
    signable = encode_typed_data(full_message=typed_data)
    signature = "0x" + signer.sign_message(signable).signature.hex().removeprefix("0x")
    # The API recovers the signer the same way. It must be the address of the key you hold.
    if Account.recover_message(signable, signature=signature).lower() != signer.address.lower():
        raise SystemExit("Signature does not recover to the signing key.")
    return signature


def place_order(order, attempts=3):
    """Signing context, sign, create. One order at a time for each Safe."""
    for _ in range(attempts):
        response = post("/orders/signing-context/", order)
        if not response.ok:
            raise SystemExit(f"signing-context: {response.status_code} {response.text}")
        context = response.json()
        if order["side"] == "bid" and context["needsApproval"]:
            raise SystemExit(f"Turn on trading for {order['currency']} on futuur.com first.")
        response = post("/orders/", {
            **order,
            "chain_id": str(context["chainId"]),
            "order_intent_signature": sign_intent(context),
            "order_intent_expiry": str(context["expiry"]),
            "order_intent_nonce": str(context["nonce"]),
            "max_usdc_raw": str(context["maxUsdcRaw"]),
        })
        if response.ok:
            return response.json()
        code = error_code(response)
        if code in KEY_DEAD:
            raise SystemExit(f"{code}: this trading key no longer works. Create a new one at {SETTINGS_URL}.")
        if code not in RETRYABLE:
            raise SystemExit(f"orders: {response.status_code} {response.text}")
    raise SystemExit("The order was refused after several signing contexts.")


if __name__ == "__main__":
    order = {
        "market": os.environ["FUTUUR_MARKET_ID"],
        "side": "bid",
        "position": "long",
        "price": os.environ["FUTUUR_PRICE"],  # close to the market price, for example the best ask
        "shares": "10",
        "currency": os.environ.get("FUTUUR_CURRENCY", "OOM"),
    }
    response = post("/orders/signing-context/", order)
    if not response.ok:
        raise SystemExit(f"signing-context: {response.status_code} {response.text}")
    print("signing with:", check_signer(response.json(), order["currency"]))
    created = place_order(order)
    print(created["id"], created["status"], created["settlement_status"])
