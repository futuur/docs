// Place one signed limit order on Futuur. Play money (OOM) by default.
// Node 18 or later. Run: npm install viem && node place_signed_order.mjs
import { createHmac } from "node:crypto";
import { recoverTypedDataAddress } from "viem";
import { privateKeyToAccount } from "viem/accounts";

const BASE = process.env.FUTUUR_API_BASE ?? "https://api.futuur.com/v2.0";
const PUBLIC_KEY = process.env.FUTUUR_PUBLIC_KEY; // HMAC public key
const PRIVATE_KEY = process.env.FUTUUR_PRIVATE_KEY; // HMAC private key
// The key that signs orders: an API trading key (any login) or the owner wallet key (wallet logins). 0x-prefixed.
const signer = privateKeyToAccount(process.env.FUTUUR_ORDER_SIGNING_KEY);
const SETTINGS_URL = "https://futuur.com/a/settings/api";

// Codes that mean "fetch a new signing context and sign again".
const RETRYABLE = new Set(["order_intent_nonce_stale", "max_usdc_raw_too_low", "order_intent_expired"]);
// Codes that mean "this trading key is finished": a person must create a new one.
const KEY_DEAD = new Set(["session_revoked", "session_expired"]);

// Python quote_plus: space becomes "+", and ! ' ( ) * are escaped.
function quotePlus(text) {
  return encodeURIComponent(text)
    .replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase())
    .replace(/%20/g, "+");
}

// HMAC-signed request. Every value is a string. GET sends them in the query, POST in the body.
async function request(method, path, values) {
  const timestamp = String(Math.floor(Date.now() / 1000));
  const params = { ...values, Key: PUBLIC_KEY, Timestamp: timestamp };
  const encode = (object) =>
    Object.keys(object)
      .sort() // code-unit order. Never localeCompare.
      .map((name) => `${quotePlus(name)}=${quotePlus(object[name])}`)
      .join("&");
  const digest = createHmac("sha512", PRIVATE_KEY).update(encode(params)).digest("hex");
  const headers = { Key: PUBLIC_KEY, Timestamp: timestamp, HMAC: digest };
  const response =
    method === "GET"
      ? await fetch(`${BASE}${path}?${encode(values)}`, { headers })
      : await fetch(`${BASE}${path}`, {
          method,
          headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify(values),
        });
  const text = await response.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch {}
  return { ok: response.ok, status: response.status, text, data };
}

const post = (path, body) => request("POST", path, body);

// The code of an on-chain 400: the entry with attr === "code".
function errorCode(response) {
  const entry = (response.data?.errors ?? []).find((e) => e.attr === "code");
  return entry ? entry.detail : null;
}

// Say which key FUTUUR_ORDER_SIGNING_KEY is, or stop. Run it once, before the first order.
async function checkSigner(context, currency) {
  if (context.ownerAddress.toLowerCase() === signer.address.toLowerCase()) return "owner wallet key";
  // Not the owner wallet, so it must be a live API trading key of this account for this currency.
  const response = await request("GET", "/me/session-delegations/active/", {
    currency,
    session_key: signer.address,
  });
  if (response.status === 200) return `API trading key, expires at ${response.data.expiry} (Unix seconds)`;
  if (response.status !== 204) {
    // 401: check the HMAC key pair. 404: trading keys are off on this host.
    throw new Error(`session-delegations/active: ${response.status} ${response.text}`);
  }
  throw new Error(
    `FUTUUR_ORDER_SIGNING_KEY (address ${signer.address}) is not a live trading key of this account ` +
      `for ${currency}, and it is not the owner wallet. Create a trading key for ${currency} at ` +
      `${SETTINGS_URL} and store its private key in FUTUUR_ORDER_SIGNING_KEY.`,
  );
}

// Sign the LimitOrderIntent of a signing context. Returns a 0x hex signature.
async function signIntent(context) {
  const { domain, types, primaryType, message } = context.eip712;
  if (domain.name !== "FutuurLimitOrder" || primaryType !== "LimitOrderIntent") {
    throw new Error("Unexpected data to sign.");
  }
  const typedData = { domain, types, primaryType, message };
  const signature = await signer.signTypedData(typedData);
  // The API recovers the signer the same way. It must be the address of the key you hold.
  const recovered = await recoverTypedDataAddress({ ...typedData, signature });
  if (recovered.toLowerCase() !== signer.address.toLowerCase()) {
    throw new Error("Signature does not recover to the signing key.");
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
    const code = errorCode(created);
    if (KEY_DEAD.has(code)) {
      throw new Error(`${code}: this trading key no longer works. Create a new one at ${SETTINGS_URL}.`);
    }
    if (!RETRYABLE.has(code)) {
      throw new Error(`orders: ${created.status} ${created.text}`);
    }
  }
  throw new Error("The order was refused after several signing contexts.");
}

const order = {
  market: process.env.FUTUUR_MARKET_ID,
  side: "bid",
  position: "long",
  price: process.env.FUTUUR_PRICE, // close to the market price, for example the best ask
  shares: "10",
  currency: process.env.FUTUUR_CURRENCY ?? "OOM",
};
const first = await post("/orders/signing-context/", order);
if (!first.ok) throw new Error(`signing-context: ${first.status} ${first.text}`);
console.log("signing with:", await checkSigner(first.data, order.currency));
const created = await placeOrder(order);
console.log(created.id, created.status, created.settlement_status);
