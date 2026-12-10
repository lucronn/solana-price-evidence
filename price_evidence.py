#!/usr/bin/env python3
"""Compare USD pool prices for a Solana mint using one qualifying pool per venue."""

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from render_report import render_report


MINT = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}\Z")
ENDPOINTS = {
    "pro": ("CoinGecko API", "https://pro-api.coingecko.com/api/v3/onchain"),
    "demo": ("CoinGecko API", "https://api.coingecko.com/api/v3/onchain"),
    "public": ("GeckoTerminal", "https://api.geckoterminal.com/api/v2"),
}
COIN_ENDPOINTS = {
    "pro": "https://pro-api.coingecko.com/api/v3",
    "demo": "https://api.coingecko.com/api/v3",
    "public": "https://api.coingecko.com/api/v3",
}
MAX_BENCHMARK_AGE = timedelta(minutes=15)


def source_url(provider, token):
    _, base = ENDPOINTS[provider]
    return f"{base}/networks/solana/tokens/{token}/pools?page=1&include=base_token%2Cquote_token"


def coin_url(provider, token):
    return f"{COIN_ENDPOINTS[provider]}/coins/solana/contract/{token}"


def request_json(url, provider):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "SolanaPriceEvidence/1.0"})
    if provider != "public":
        key_name = f"COINGECKO_{provider.upper()}_API_KEY"
        key = os.environ.get(key_name)
        if not key:
            raise ValueError(f"Set {key_name} before using --provider {provider}.")
        request.add_unredirected_header(f"x-cg-{provider}-api-key", key)
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def capture_pools(provider, token):
    try:
        data = request_json(source_url(provider, token), provider)
    except HTTPError as error:
        raise ValueError(f"Pool data request returned HTTP {error.code}. Check access or retry later.") from None
    except (URLError, TimeoutError):
        raise ValueError("Could not reach the pool data provider.") from None

    coin = None
    benchmark_error = None
    try:
        coin = request_json(coin_url(provider, token), provider)
    except HTTPError as error:
        if error.code == 404:
            benchmark_error = "CoinGecko has no market listing for this mint."
        elif error.code == 429:
            retry_after = error.headers.get("Retry-After", "")
            retry = f" Retry after {retry_after} seconds." if retry_after.isdecimal() else ""
            benchmark_error = "CoinGecko rate limited the market lookup." + retry
        else:
            benchmark_error = f"CoinGecko market lookup returned HTTP {error.code}."
    except (URLError, TimeoutError, ValueError):
        benchmark_error = "Could not read the CoinGecko market lookup."
    return {
        "token": token,
        "provider": provider,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "response": data,
        "coin_response": coin,
        "benchmark_error": benchmark_error,
    }


def decimal_field(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    # Limit precision and exponent to a generous range for USD provider fields.
    if result.is_finite() and result >= 0 and -60 <= result.adjusted() <= 60:
        return result
    return None


def mint_price(attributes, relationships, token):
    token_id = f"solana_{token}"
    for side in ("base", "quote"):
        if relation_id(relationships, f"{side}_token") == token_id:
            price = decimal_field(attributes.get(f"{side}_token_price_usd"))
            return price if price else None
    return None


def relation_id(relationships, name):
    value = (relationships.get(name) or {}).get("data") or {}
    return value.get("id")


def swaps_last_hour(attributes):
    window = ((attributes.get("transactions") or {}).get("h1")) or {}
    buys, sells = window.get("buys"), window.get("sells")
    if type(buys) is int and type(sells) is int and buys >= 0 and sells >= 0:
        return buys + sells
    return None


def pool_status(price, reserve, swaps, venue, min_reserve, min_swaps):
    if price is None:
        return "missing_price"
    if reserve is None:
        return "missing_reserve"
    if swaps is None:
        return "missing_activity"
    if not venue:
        return "missing_venue"
    if reserve < min_reserve:
        return "below_reserve"
    if swaps < min_swaps:
        return "below_activity"
    return "other_pool"


def decimal_text(value):
    return format(value, "f") if value is not None else None


def response_digest(data):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def market_benchmark(capture, reference):
    coin = capture.get("coin_response")
    if not isinstance(coin, dict):
        return None
    platforms = coin.get("platforms") or {}
    if platforms.get("solana") != capture["token"]:
        return None
    market = coin.get("market_data") or {}
    price = decimal_field((market.get("current_price") or {}).get("usd"))
    updated = market.get("last_updated") or coin.get("last_updated")
    asset_id = coin.get("id")
    if not price or not isinstance(updated, str) or not isinstance(asset_id, str) or not asset_id:
        return None
    try:
        when = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        age = datetime.fromisoformat(capture["fetched_at"]) - when
    except (ValueError, TypeError):
        return None
    stale = not -timedelta(minutes=1) <= age <= MAX_BENCHMARK_AGE
    difference = None if stale or reference is None else (reference / price - 1) * 10_000
    return {
        "asset_id": asset_id,
        "price_usd": decimal_text(price),
        "updated_at": updated,
        "source_url": coin_url(capture["provider"], capture["token"]),
        "difference_bps": decimal_text(difference),
        "stale": stale,
        "response_sha256": response_digest(coin),
    }


def summarize(capture, min_reserve, min_swaps, min_venues):
    token = capture["token"]
    provider = capture["provider"]
    response = capture["response"]
    data = response.get("data")
    if not isinstance(data, list):
        raise ValueError("The provider response is missing a pool list.")
    asset = next(
        (obj["attributes"] for obj in response.get("included", []) if obj["id"] == f"solana_{token}"),
        {},
    )
    pool_rows = {}
    venue_pools = {}
    for pool in data:
        attributes = pool.get("attributes") or {}
        relationships = pool.get("relationships") or {}
        address = attributes.get("address")
        if not isinstance(address, str) or not MINT.fullmatch(address):
            raise ValueError("The provider returned a pool with an invalid Solana address.")
        if address in pool_rows:
            raise ValueError(f"The provider returned pool {address} twice.")
        venue = relation_id(relationships, "dex")
        price = mint_price(attributes, relationships, token)
        reserve = decimal_field(attributes.get("reserve_in_usd"))
        swaps = swaps_last_hour(attributes)
        status = pool_status(price, reserve, swaps, venue, min_reserve, min_swaps)
        row = {
            "pool_address": address,
            "pool_name": str(attributes.get("name") or address),
            "venue": str(venue) if venue else None,
            "price_usd": price,
            "reserve_usd": reserve,
            "swaps_1h": swaps,
            "status": status,
            "deviation_bps": None,
        }
        pool_rows[address] = row
        if status == "other_pool":
            venue_pools.setdefault(row["venue"], []).append(row)

    selected = [
        min(rows, key=lambda row: (-row["reserve_usd"], row["pool_address"]))
        for rows in venue_pools.values()
    ]
    for row in selected:
        row["status"] = "included"

    prices = [row["price_usd"] for row in selected]
    reference = spread = None
    if len(prices) >= min_venues:
        reference = median(prices)
        spread = (max(prices) - min(prices)) / reference * 10_000
        for row in selected:
            row["deviation_bps"] = (row["price_usd"] - reference) / reference * 10_000

    rows = sorted(pool_rows.values(), key=lambda row: (
        row["status"] != "included", -(row["reserve_usd"] or 0), row["pool_address"],
    ))
    for row in rows:
        for field in ("price_usd", "reserve_usd", "deviation_bps"):
            if isinstance(row[field], Decimal):
                row[field] = decimal_text(row[field])

    return {
        "token": token,
        "asset_name": asset.get("name"),
        "asset_symbol": asset.get("symbol"),
        "fetched_at": capture["fetched_at"],
        "source": ENDPOINTS[provider][0],
        "source_url": source_url(provider, token),
        "response_sha256": response_digest(response),
        "benchmark": market_benchmark(capture, reference),
        "parameters": {
            "min_reserve_usd": decimal_text(min_reserve),
            "min_swaps_1h": min_swaps,
            "min_venues": min_venues,
        },
        "summary": {
            "pools_returned": len(rows),
            "pools_eligible": sum(map(len, venue_pools.values())),
            "venues": len(selected),
            "reference_usd": decimal_text(reference),
            "range_bps": decimal_text(spread),
        },
        "pools": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("token", help="Solana mint address")
    parser.add_argument("--provider", choices=ENDPOINTS, help="Defaults to Pro, Demo, or public based on configured keys")
    parser.add_argument("--min-reserve", default="25000", help="Minimum reported liquidity in USD per pool (default 25000)")
    parser.add_argument("--min-swaps", type=int, default=5, help="Minimum reported swaps over one hour (default 5)")
    parser.add_argument("--min-venues", type=int, default=3, help="Minimum qualified DEX labels for a reference (default 3)")
    parser.add_argument("--snapshot-in", type=Path, help="Reproduce a saved pool capture without network access")
    parser.add_argument("--snapshot-out", type=Path, help="Save the API response for reproduction")
    parser.add_argument("--require-benchmark", action="store_true", help="Require a fresh CoinGecko market benchmark")
    parser.add_argument("--output", type=Path, default=Path("index.html"), help="Standalone HTML report path")
    parser.add_argument("--json-out", type=Path, help="Also write a machine-readable report")
    args = parser.parse_args()
    if not MINT.fullmatch(args.token):
        parser.error("token must be a Solana mint address")
    reserve = decimal_field(args.min_reserve)
    if reserve is None or args.min_swaps < 0 or args.min_venues < 2:
        parser.error("reserve and swaps must be nonnegative, and at least two venues are required")
    provider = args.provider
    if provider is None:
        provider = next(
            (p for p in ("pro", "demo") if os.environ.get(f"COINGECKO_{p.upper()}_API_KEY")),
            "public",
        )
    try:
        if args.snapshot_in:
            capture = json.loads(args.snapshot_in.read_text())
            if capture["token"] != args.token or capture["provider"] not in ENDPOINTS:
                raise ValueError("Snapshot token or provider does not match.")
            datetime.fromisoformat(capture["fetched_at"])
        else:
            capture = capture_pools(provider, args.token)
        report = summarize(capture, reserve, args.min_swaps, args.min_venues)
        benchmark = report["benchmark"]
        if args.require_benchmark and (benchmark is None or benchmark["stale"]):
            raise ValueError(capture.get("benchmark_error") or "No fresh CoinGecko benchmark for this mint.")
        if not args.snapshot_in and capture["benchmark_error"]:
            print(capture["benchmark_error"], file=sys.stderr)
        html = render_report(report)
        if args.snapshot_out:
            args.snapshot_out.write_text(json.dumps(capture, indent=2) + "\n", encoding="utf-8")
        if args.json_out:
            args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        args.output.write_text(html, encoding="utf-8")
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    print(f"{args.output} from {report['source']} ({report['summary']['venues']} qualifying DEX labels)")


if __name__ == "__main__":
    sys.exit(main())
