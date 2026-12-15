// Sign a LimitOrderIntent with ethers v6. Prints the signature.
// Usage: FUTUUR_OWNER_KEY=0x... node sign_intent_ethers.mjs context.json
import { readFileSync } from "node:fs";
import { Wallet, verifyTypedData } from "ethers";

const owner = new Wallet(process.env.FUTUUR_OWNER_KEY);

export async function signIntent(context) {
  const { domain, types, message } = context.eip712;
  // ethers takes the types without EIP712Domain, which is how the API returns them.
  const signature = await owner.signTypedData(domain, types, message);
  if (verifyTypedData(domain, types, message, signature) !== owner.address) {
    throw new Error("Signature does not recover to the owner wallet.");
  }
  return signature;
}

const context = JSON.parse(readFileSync(process.argv[2], "utf8"));
console.log(await signIntent(context));
