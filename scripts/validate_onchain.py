#!/usr/bin/env python3
"""Check sampled trades against the Polygon blockchain (ground truth).

For every sampled (transactionHash, wallet, asset) key, reads the transaction
receipt from a public Polygon RPC and counts the exchange's OrderFilled events
in which the wallet is the order maker and the asset is one side of the fill.
Every Polymarket fill emits one such event per order, so the number of trade
rows we hold for the key (from either API) should equal this count, and the
block time should equal our timestamp.

OrderFilled(bytes32 indexed orderHash, address indexed maker, address indexed
taker, uint256 makerAssetId, uint256 takerAssetId, uint256 makerAmountFilled,
uint256 takerAmountFilled, uint256 fee); topic0 below was identified on the two
known multi-fill transactions in docs/PROJECT_STATE.md (finding 1).

Usage: .venv/bin/python scripts/validate_onchain.py <keys.csv> <out.csv>
    keys.csv columns: tx, wallet, asset   (0x… text; asset as decimal string)
"""

from __future__ import annotations

import csv
import sys
import time

import requests

RPC = "https://polygon.drpc.org"
# Two exchange contract versions emit OrderFilled with different topic0 but the
# same indexed fields and data layout (found on the 2026-10-21 sample).
ORDER_FILLED = {
    "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee",
    "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6",
}
PAUSE = 0.25  # be gentle with a free public endpoint

_s = requests.Session()


def call(method: str, params: list) -> dict:
    for attempt in range(8):
        try:
            r = _s.post(RPC, json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1}, timeout=60)
            j = r.json()
            if "result" in j and j["result"] is not None:
                time.sleep(PAUSE)
                return j["result"]
        except (requests.RequestException, ValueError):
            pass
        time.sleep(min(30, 2 ** attempt))
    raise RuntimeError(f"{method} failed for {params}")


def main() -> None:
    keys = list(csv.DictReader(open(sys.argv[1])))
    by_tx: dict = {}
    for k in keys:
        by_tx.setdefault(k["tx"].lower(), []).append(k)
    blocks: dict = {}
    out = open(sys.argv[2], "w", newline="")
    w = csv.writer(out)
    w.writerow(["tx", "wallet", "asset", "status", "block_ts", "chain_fills", "chain_shares"])
    for i, (tx, ks) in enumerate(by_tx.items(), 1):
        rc = call("eth_getTransactionReceipt", [tx])
        bn = rc["blockNumber"]
        if bn not in blocks:
            blocks[bn] = int(call("eth_getBlockByNumber", [bn, False])["timestamp"], 16)
        fills = [l for l in rc["logs"] if l["topics"] and l["topics"][0] in ORDER_FILLED and len(l["topics"]) > 2]
        for k in ks:
            topic_wallet = "0x" + "0" * 24 + k["wallet"].lower()[2:]
            asset = int(k["asset"])
            n, shares = 0, []
            for l in fills:
                if l["topics"][2].lower() != topic_wallet:
                    continue
                d = l["data"][2:]
                maker_asset, taker_asset = int(d[0:64], 16), int(d[64:128], 16)
                maker_amt, taker_amt = int(d[128:192], 16), int(d[192:256], 16)
                if asset == maker_asset:
                    n += 1
                    shares.append(maker_amt / 1e6)
                elif asset == taker_asset:
                    n += 1
                    shares.append(taker_amt / 1e6)
            w.writerow([tx, k["wallet"].lower(), k["asset"], int(rc["status"], 16), blocks[bn], n,
                        "|".join(f"{x:.6f}" for x in sorted(shares))])
        if i % 50 == 0:
            out.flush()
            print(f"{i}/{len(by_tx)} transactions", flush=True)
    out.close()


if __name__ == "__main__":
    main()
