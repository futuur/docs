use alloy_primitives::{address, U256};
use alloy_signer::SignerSync;
use alloy_signer_local::PrivateKeySigner;
use alloy_sol_types::{eip712_domain, sol, SolStruct};

sol! {
    struct LimitOrderIntent {
        uint256 orderId;
        uint256 chainId;
        address safeAddress;
        uint256 marketId;
        string side;
        string position;
        uint256 priceRaw;
        uint256 sharesRaw;
        uint256 maxUsdcRaw;
        uint256 nonce;
        uint256 expiry;
    }
}

fn main() {
    // Fill these from the signing context. The values below are the fixed message of the guide.
    let domain = eip712_domain! {
        name: "FutuurLimitOrder",
        version: "1",
        chain_id: 8453,
        verifying_contract: address!("0000000000000000000000000000000000000000"),
    };
    let intent = LimitOrderIntent {
        orderId: U256::from(0),
        chainId: U256::from(8453),
        safeAddress: address!("000000000000000000000000000000000000dEaD"),
        marketId: U256::from(3801),
        side: "bid".to_string(),
        position: "long".to_string(),
        priceRaw: U256::from(42),
        sharesRaw: U256::from(300),
        maxUsdcRaw: U256::from(1296540),
        nonce: U256::from(17),
        expiry: U256::from(1799539200u64),
    };
    let digest = intent.eip712_signing_hash(&domain);
    println!("{digest}");

    // An API trading key or the owner wallet key.
    if let Ok(key) = std::env::var("FUTUUR_ORDER_SIGNING_KEY") {
        let signer: PrivateKeySigner = key.parse().expect("order signing private key");
        let signature = signer.sign_hash_sync(&digest).expect("sign");
        println!("0x{}", alloy_primitives::hex::encode(signature.as_bytes()));
    }
}
