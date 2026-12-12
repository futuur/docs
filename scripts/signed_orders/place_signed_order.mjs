// Place one signed limit order on Futuur. Play money (OOM) by default.
// Node 18 or later. Run: npm install viem && node place_signed_order.mjs
import { createHmac } from "node:crypto";
import { recoverTypedDataAddress } from "viem";
import { privateKeyToAccount } from "viem/accounts";

const BASE = process.env.FUTUUR_API_BASE ?? "https://api.futuur.com/v2.0";
const PUBLIC_KEY = process.env.FUTUUR_PUBLIC_KEY; // HMAC public key
const PRIVATE_KEY = process.env.FUTUUR_PRIVATE_KEY; // HMAC private key
const owner = privateKeyToAccount(process.env.FUTUUR_OWNER_KEY); // owner wallet private key, 0x-prefixed

// Codes that mean "fetch a new signing context and sign again".
const RETRYABLE = new Set(["order_intent_nonce_stale", "max_usdc_raw_too_low", "order_intent_expired"]);

// Python quote_plus: space becomes "+", and ! ' ( ) * are escaped.
function quotePlus(text) {
  return encodeURIComponent(text)
    .replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase())
    .replace(/%20/g, "+");
}

// HMAC-signed POST. Every value in `body` is a string.
async function post(path, body) {
  const timestamp = String(Math.floor(Date.now() / 1000));
  const params = { ...body, Key: PUBLIC_KEY, Timestamp: timestamp };
  const message = Object.keys(params)
    .sort() // code-unit order. Never localeCompare.
    .map((name) => `${quotePlus(name)}=${quotePlus(params[name])}`)
    .join("&");
  const digest = createHmac("sha512", PRIVATE_KEY).update(message).digest("hex");
  const response = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { Key: PUBLIC_KEY, Timestamp: timestamp, HMAC: digest, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const text = await response.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch {}
  return { ok: response.ok, status: response.status, text, data };
}

// The code of an on-chain 400: the entry with attr === "code".
function errorCode(response) {
  const entry = (response.data?.errors ?? []).find((e) => e.attr === "code");
  return entry ? entry.detail : null;
}

// Sign the LimitOrderIntent of a signing context. Returns a 0x hex signature.
async function signIntent(context) {
  const { domain, types, primaryType, message } = context.eip712;
  if (domain.name !== "FutuurLimitOrder" || primaryType !== "LimitOrderIntent") {
    throw new Error("Unexpected data to sign.");
  }
  if (context.ownerAddress.toLowerCase() !== owner.address.toLowerCase()) {
    throw new Error("FUTUUR_OWNER_KEY is not the wallet that owns this Safe.");
  }
  const typedData = { domain, types, primaryType, message };
  const signature = await owner.signTypedData(typedData);
  // The API runs this same check: the signature must recover to the owner wallet.
  const recovered = await recoverTypedDataAddress({ ...typedData, signature });
  if (recovered.toLowerCase() !== owner.address.toLowerCase()) {
    throw new Error("Signature does not recover to the owner wallet.");
  }
  return signature;
}

// Signing context, sign, create. One order at a time for each Safe.
async function placeOrder(order, attempts = 3) {
  for (let attempt = 0; attempt < attempts; attempt++) {
    const contextResponse = await post("/orders/signing-context/", order);
    if (!contextResponse.ok) {
      throw new Error(`signing-context: ${contextResponse.status} ${contextResponse.text}`);
    }
    const context = contextResponse.data;
    if (order.side === "bid" && context.needsApproval) {
      throw new Error(`Turn on trading for ${order.currency} on futuur.com first.`);
    }
    const created = await post("/orders/", {
      ...order,
      chain_id: String(context.chainId),
      order_intent_signature: await signIntent(context),
      order_intent_expiry: String(context.expiry),
      order_intent_nonce: String(context.nonce),
      max_usdc_raw: String(context.maxUsdcRaw),
    });
    if (created.ok) return created.data;
    if (!RETRYABLE.has(errorCode(created))) {
      throw new Error(`orders: ${created.status} ${created.text}`);
    }
  }
  throw new Error("The order was refused after several signing contexts.");
}

const created = await placeOrder({
  market: process.env.FUTUUR_MARKET_ID,
  side: "bid",
  position: "long",
  price: "0.05",
  shares: "10",
  currency: process.env.FUTUUR_CURRENCY ?? "OOM",
});
console.log(created.id, created.status, created.settlement_status);
