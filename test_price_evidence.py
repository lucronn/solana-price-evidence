import json
import unittest
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from price_evidence import capture_pools, summarize


TOKEN = "A" * 32


def pool(letter, dex, price, reserve, swaps=20, *, side="base"):
    return {
        "attributes": {
            "address": letter * 32,
            "name": f"{dex} pool",
            f"{side}_token_price_usd": price,
            "token_price_usd": "9000",
            "reserve_in_usd": reserve,
            "transactions": {"h1": {"buys": swaps, "sells": 0}},
        },
        "relationships": {
            f"{side}_token": {"data": {"id": f"solana_{TOKEN}"}},
            "dex": {"data": {"id": dex}},
        },
    }


def report(pools, coin=None):
    return summarize(
        {
            "token": TOKEN,
            "provider": "public",
            "fetched_at": "2026-12-10T06:00:00+00:00",
            "response": {"data": pools},
            "coin_response": coin,
        },
        Decimal("25000"),
        5,
        3,
    )


class PriceEvidenceTest(unittest.TestCase):
    def test_authenticated_request_keeps_keys_out_of_urls_and_captures(self):
        for provider, host in (
            ("pro", "pro-api.coingecko.com"),
            ("demo", "api.coingecko.com"),
        ):
            with self.subTest(provider=provider):
                key = "fixture-credential"
                with patch.dict("os.environ", {f"COINGECKO_{provider.upper()}_API_KEY": key}):
                    with patch("price_evidence.urlopen", side_effect=[
                        BytesIO(b'{"data":[]}'), BytesIO(b'{"id":"sample-coin"}'),
                    ]) as load:
                        snapshot = capture_pools(provider, TOKEN)
                self.assertEqual(load.call_count, 2)
                for call in load.call_args_list:
                    request = call.args[0]
                    self.assertEqual(request.host, host)
                    self.assertIn(key, request.unredirected_hdrs.values())
                    self.assertNotIn(key, request.full_url)
                self.assertNotIn(key, json.dumps(snapshot))

    def test_benchmark_requires_exact_mint_and_checks_freshness_against_capture_time(self):
        pools = [
            pool("B", "venue-a", "0.99", "300000"),
            pool("C", "venue-b", "1.02", "250000"),
            pool("D", "venue-c", "1.03", "31000"),
        ]
        coin = {
            "id": "sample-coin",
            "platforms": {"solana": TOKEN},
            "market_data": {"current_price": {"usd": 1}, "last_updated": "2026-12-10T05:55:00Z"},
        }
        benchmark = report(pools, coin)["benchmark"]
        self.assertEqual(Decimal(benchmark["difference_bps"]), 200)
        self.assertFalse(benchmark["stale"])
        self.assertEqual(benchmark["price_usd"], "1")
        self.assertIsNone(report(pools[:2], coin)["benchmark"]["difference_bps"])

        coin["market_data"]["last_updated"] = "2026-12-10T05:44:59Z"
        benchmark = report(pools, coin)["benchmark"]
        self.assertTrue(benchmark["stale"])
        self.assertIsNone(benchmark["difference_bps"])

        coin["platforms"]["solana"] = TOKEN.lower()
        self.assertIsNone(report(pools, coin)["benchmark"])

    def test_selects_one_liquid_pool_per_venue_and_uses_the_matching_token_side(self):
        result = report([
            pool("B", "venue-a", "0.99", "300000", side="quote"),
            pool("C", "venue-a", "3.35", "250000"),
            pool("D", "venue-b", "1", "25000", 5),
            pool("E", "venue-c", "1.02", "31000"),
            pool("F", "inactive", "5.50", "250000", 4),
            pool("G", "thin", "5.75", "24999"),
        ])
        self.assertEqual(result["summary"], {
            "pools_returned": 6,
            "pools_eligible": 4,
            "venues": 3,
            "reference_usd": "1",
            "range_bps": "300.00",
        })
        rows = {row["pool_address"][0]: row for row in result["pools"]}
        self.assertEqual(Decimal(rows["B"]["deviation_bps"]), -100)
        self.assertEqual(Decimal(rows["E"]["deviation_bps"]), 200)
        self.assertEqual(rows["C"]["status"], "other_pool")
        self.assertEqual(rows["F"]["status"], "below_activity")
        self.assertEqual(rows["G"]["status"], "below_reserve")

    def test_withholds_market_reference_for_only_two_qualified_venues(self):
        result = report([
            pool("B", "venue-a", "1.01", "50000"),
            pool("C", "venue-b", "0.99", "70000"),
            pool("D", "venue-c", "NaN", "90000"),
        ])
        self.assertEqual(result["summary"]["venues"], 2)
        self.assertIsNone(result["summary"]["reference_usd"])
        self.assertIsNone(result["summary"]["range_bps"])
        self.assertTrue(all(row["deviation_bps"] is None for row in result["pools"]))
        self.assertTrue(any(row["status"] == "missing_price" for row in result["pools"]))

    def test_ties_use_the_same_pool_independent_of_response_order(self):
        first = pool("B", "venue-a", "0.99", "50000")
        second = pool("C", "venue-a", "1.05", "50000")
        self.assertEqual(report([first, second])["pools"], report([second, first])["pools"])
        self.assertEqual(report([second, first])["pools"][0]["pool_address"], "B" * 32)


if __name__ == "__main__":
    unittest.main()
