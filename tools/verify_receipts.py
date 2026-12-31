#!/usr/bin/env python3
"""Look up the payment receipts named in reviews. Standard library only.
A payment receipt counts in full only when its transaction is found on the stated network, succeeded, and was mined before the review's observed date.
This does NOT yet check who was paid; see RULES.md.
Usage: verify_receipts.py FILE ..."""
import datetime
import http.client
import json
import os
import sys
import urllib.request
from pathlib import Path

RPC = {
    "base": "https://mainnet.base.org",
    "ethereum": "https://ethereum-rpc.publicnode.com",
    "arbitrum": "https://arb1.arbitrum.io/rpc",
    "optimism": "https://mainnet.optimism.io",
}
UA = "a2areviews-checker/0.1 (+https://a2areviews.org)"


def rpc(url, method, params):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def verify_payment(network, tx_hash, observed_at, call=rpc):
    """Return {status, detail, ...}. status: confirmed, not-found, failed-tx, after-review, unsupported-network, unreachable."""
    url = RPC.get(str(network).lower())
    if not url:
        return {"status": "unsupported-network", "detail": f"no lookup for network {network!r} yet"}
    try:
        rec = call(url, "eth_getTransactionReceipt", [tx_hash]).get("result")
        if not rec:
            return {"status": "not-found", "detail": f"no such transaction on {network}"}
        if rec.get("status") != "0x1":
            return {"status": "failed-tx", "detail": "the transaction failed on chain"}
        block = call(url, "eth_getBlockByNumber", [rec["blockNumber"], False]).get("result") or {}
        mined = datetime.datetime.fromtimestamp(int(block["timestamp"], 16), datetime.UTC)
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, OverflowError) as e:
        # A network failure or a malformed answer: never guess.
        return {"status": "unreachable", "detail": f"lookup failed: {type(e).__name__}"}
    when = datetime.datetime.fromisoformat(str(observed_at))
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.UTC) + datetime.timedelta(days=1)  # a bare date covers the whole day
    if mined > when:
        return {"status": "after-review", "detail": "the payment was mined after the date the review says it observed",
                "mined_at": mined.isoformat(), "block": int(rec["blockNumber"], 16)}
    return {"status": "confirmed", "detail": f"found on {network}, succeeded, mined {mined.date()}",
            "mined_at": mined.isoformat(), "block": int(rec["blockNumber"], 16)}


CACHE = os.environ.get("A2AREVIEWS_CACHE", "/var/tmp/a2areviews-receipts.json")


def check_review(r, call=rpc, cache=None):
    """Result for a review's payment receipt (None for other kinds). Confirmed results are cached for good; others are retried."""
    rc = r["receipt"]
    if rc["kind"] != "payment":
        return None
    key = f'{rc["network"].lower()}:{rc["tx_hash"].lower()}:{r["observed_at"]}'
    cache = {} if cache is None else cache
    if cache.get(key, {}).get("status") == "confirmed":
        return cache[key]
    cache[key] = verify_payment(rc["network"], rc["tx_hash"], r["observed_at"], call)
    return cache[key]


def main(files):
    for f in files:
        r = json.loads(Path(f).read_text(encoding="utf-8"))
        print(f, "->", check_review(r) or "not a payment receipt")


if __name__ == "__main__":
    main(sys.argv[1:])
