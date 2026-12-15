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
owner = Account.from_key(os.environ["FUTUUR_OWNER_KEY"])  # owner wallet private key

# Codes that mean "fetch a new signing context and sign again".
RETRYABLE = {"order_intent_nonce_stale", "max_usdc_raw_too_low", "order_intent_expired"}


def post(path, body):
    """HMAC-signed POST. Every value in `body` is a string."""
    timestamp = str(int(time.time()))
    params = {**body, "Key": PUBLIC_KEY, "Timestamp": timestamp}
    message = urlencode(sorted(params.items()))
    digest = hmac.new(PRIVATE_KEY.encode(), message.encode(), hashlib.sha512).hexdigest()
    headers = {"Key": PUBLIC_KEY, "Timestamp": timestamp, "HMAC": digest}
    return requests.post(f"{BASE}{path}", json=body, headers=headers, timeout=60)


def error_code(response):
    """The code of an on-chain 400: the entry with attr == "code"."""
    try:
        errors = response.json().get("errors", [])
    except ValueError:
        return None
    return next((e["detail"] for e in errors if e.get("attr") == "code"), None)


def sign_intent(context):
    """Sign the LimitOrderIntent of a signing context. Returns a 0x hex signature."""
    eip712 = context["eip712"]
    if eip712["domain"]["name"] != "FutuurLimitOrder" or eip712["primaryType"] != "LimitOrderIntent":
        raise SystemExit("Unexpected data to sign.")
    if context["ownerAddress"].lower() != owner.address.lower():
        raise SystemExit("FUTUUR_OWNER_KEY is not the wallet that owns this Safe.")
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
    signature = "0x" + owner.sign_message(signable).signature.hex().removeprefix("0x")
    # The API runs this same check: the signature must recover to the owner wallet.
    if Account.recover_message(signable, signature=signature).lower() != owner.address.lower():
        raise SystemExit("Signature does not recover to the owner wallet.")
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
        if error_code(response) not in RETRYABLE:
            raise SystemExit(f"orders: {response.status_code} {response.text}")
    raise SystemExit("The order was refused after several signing contexts.")


if __name__ == "__main__":
    created = place_order({
        "market": os.environ["FUTUUR_MARKET_ID"],
        "side": "bid",
        "position": "long",
        "price": "0.05",
        "shares": "10",
        "currency": os.environ.get("FUTUUR_CURRENCY", "OOM"),
    })
    print(created["id"], created["status"], created["settlement_status"])
