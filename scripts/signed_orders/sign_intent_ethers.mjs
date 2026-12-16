// Sign a LimitOrderIntent with ethers v6. Prints the signature.
// Usage: FUTUUR_ORDER_SIGNING_KEY=0x... node sign_intent_ethers.mjs context.json
import { readFileSync } from "node:fs";
import { Wallet, verifyTypedData } from "ethers";

const signer = new Wallet(process.env.FUTUUR_ORDER_SIGNING_KEY); // API trading key or owner wallet key

export async function signIntent(context) {
  const { domain, types, message } = context.eip712;
  // ethers takes the types without EIP712Domain, which is how the API returns them.
  const signature = await signer.signTypedData(domain, types, message);
  if (verifyTypedData(domain, types, message, signature) !== signer.address) {
    throw new Error("Signature does not recover to the signing key.");
  }
  return signature;
}

const context = JSON.parse(readFileSync(process.argv[2], "utf8"));
console.log(await signIntent(context));
