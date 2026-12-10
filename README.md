# Solana Price Evidence

Generate a shareable report that shows where a Solana token's displayed USD price comes from. Compare the prices reported by qualifying DEX pools and inspect the liquidity, activity, and selection decision for every returned pool.

## Run it

Use Python 3.10 or later. The CLI has no third-party dependencies. Set `COINGECKO_PRO_API_KEY` for an Analyst or other paid-plan key, or `COINGECKO_DEMO_API_KEY` for a Demo key. Keep credentials in your shell environment. The program sends a key in an HTTPS request header and keeps it out of the report and captures.

```sh
mkdir -p reports captures
mint=Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB
python3 price_evidence.py "$mint" --provider pro \
  --output reports/usdt.html --json-out reports/usdt.json \
  --snapshot-out captures/usdt.json
```

Open the HTML in any browser. Set `--provider demo` for a CoinGecko Demo key or `--provider public` to try the same analysis with GeckoTerminal without credentials. The report names its actual provider. Without an explicit provider, the CLI chooses Pro if configured, then Demo, then the public provider.

Re-render a point-in-time capture with the same defaults or try different inclusion thresholds offline.

```sh
python3 price_evidence.py "$mint" --snapshot-in captures/usdt.json \
  --output reports/usdt-strict.html --min-reserve 100000 --min-swaps 20
```

## How CoinGecko API is used

CoinGecko's top-pools endpoint supplies pool addresses, token sides, provider-reported USD prices and reserves, DEX identifiers, and the buys and sells in the last hour. The report audits the first page returned by the provider, which covers up to 20 pools ranked by liquidity and 24-hour volume. The output carries the query URL, retrieval time, selection thresholds, and SHA-256 of the canonicalized API response. Point-in-time captures contain the response and can regenerate a report without requesting fresh data.

## How Solana is used

The report is keyed by Solana mint address and checks each returned pool's token identifiers. It reads the base-side or quote-side USD price for that mint, so inverse pool names and duplicate token symbols do not change which price enters the calculation. Pool addresses link back to the corresponding Solana records in GeckoTerminal.

## How to read the report

1. A pool needs a positive mint price, a DEX identifier, at least $25,000 in reported reserves, and five buys or sells combined in the last hour. The evidence table shows why each excluded pool missed the default gates.
2. For each qualifying DEX identifier, keep the pool with the highest reported reserves. Pool addresses break exact reserve ties for reproducibility.
3. With at least three qualifying DEX identifiers, compute an equally weighted median and report the range from the lowest to highest selected prices in basis points relative to that median. With thinner coverage, show the pool evidence and leave the reference and range unset.

These thresholds define the sample. DEX identifiers can share an operator, and all reported values come from one data provider. Reserves are the provider-reported pool value, while activity is the number of swaps. The report compares reported prices at retrieval time. It does not estimate execution price, fees, or slippage.

## Data sources

- [CoinGecko API](https://www.coingecko.com/en/api/)
- [CoinGecko top pools documentation](https://docs.coingecko.com/reference/top-pools-contract-address)
- [GeckoTerminal](https://www.geckoterminal.com/)
