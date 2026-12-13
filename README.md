# Solana Price Evidence

Generate a shareable report that compares CoinGecko's market price for a token with a sample of Solana DEX pool prices. Inspect the liquidity, activity, and selection decision behind the Solana reference.

## Long Tail Analytics hackathon

Built on December 10, 2026 for CoinGecko's Long Tail Analytics track, this project adds a standalone, auditable Solana price-evidence report. Given a Solana mint, it records the CoinGecko contract-market benchmark alongside the eligible onchain pool sample, names the data source for every value, and withholds a local reference when liquidity or recent activity is too thin to support one. The hosted demo includes both a seven-venue USDT example and a sparse-market SAMO example.

Live demo: https://lucronn.github.io/solana-price-evidence/

## Run it

Use Python 3.10 or later. The CLI has no third-party dependencies. Set `COINGECKO_PRO_API_KEY` for an Analyst or other paid-plan key, or `COINGECKO_DEMO_API_KEY` for a Demo key. Keep credentials in your shell environment. The program sends a key in an HTTPS request header and keeps it out of the report and captures.

```sh
mkdir -p reports captures
mint=Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB
python3 price_evidence.py "$mint" --provider pro \
  --output reports/usdt.html --json-out reports/usdt.json \
  --snapshot-out captures/usdt.json
```

Open the HTML in any browser. Set `--provider demo` for a CoinGecko Demo key. Use `--provider public` to read pools from GeckoTerminal and request the market benchmark through CoinGecko's public endpoint without credentials. Its anonymous limit can defer the benchmark. Add `--require-benchmark` when a report needs a fresh market price. Without an explicit provider, the CLI chooses Pro if configured, then Demo, then the public provider.

Re-render a point-in-time capture with the same defaults or try different inclusion thresholds offline.

```sh
python3 price_evidence.py "$mint" --snapshot-in captures/usdt.json \
  --output reports/usdt-strict.html --min-reserve 100000 --min-swaps 20
```

## How CoinGecko API is used

CoinGecko's contract market endpoint supplies the market price and its update time for the exact Solana mint. The report shows the Solana reference's difference from that price in basis points. It suppresses the comparison when the market price was over 15 minutes old at collection, its update time was over one minute ahead of collection, or venue coverage was insufficient.

With a CoinGecko key, its top-pools endpoint supplies the Solana sample as well. The public mode obtains the same pool fields from GeckoTerminal. The report audits the first page returned by the pool provider, which covers up to 20 pools ranked by liquidity and 24-hour volume. The JSON report carries source URLs and SHA-256 digests of the canonicalized API responses. Point-in-time captures regenerate the same report offline.

## How Solana is used

The report is keyed by Solana mint address and checks each returned pool's token identifiers. It reads the base-side or quote-side USD price for that mint, so inverse pool names and duplicate token symbols do not change which price enters the calculation. Pool addresses link back to the corresponding Solana records in GeckoTerminal.

## How to read the report

1. A pool needs a positive mint price, a DEX identifier, at least $25,000 in reported reserves, and five buys or sells combined in the last hour. The evidence table shows why each excluded pool missed the default gates.
2. For each qualifying DEX identifier, keep the pool with the highest reported reserves. Pool addresses break exact reserve ties for reproducibility.
3. With at least three qualifying DEX identifiers, compute an equally weighted median and report the range from the lowest to highest selected prices in basis points relative to that median. With thinner coverage, show the pool evidence and leave the reference and range unset.

These thresholds define the pool sample. DEX identifiers can share an operator. CoinGecko's market price may incorporate sources also present in the pool sample. The comparison measures the difference between two reported price summaries at retrieval time. Execution prices also depend on available liquidity, fees, and slippage.

## Data sources

- [CoinGecko API](https://www.coingecko.com/en/api/)
- [CoinGecko contract market documentation](https://docs.coingecko.com/reference/coins-contract-address)
- [CoinGecko top pools documentation](https://docs.coingecko.com/reference/top-pools-contract-address)
- [GeckoTerminal](https://www.geckoterminal.com/)

## Sample report

The December 10 capture compared a seven-venue USDT sample with the CoinGecko market benchmark. Replaying the same capture with a $15 million reserve threshold left one qualifying venue.

A smaller token produced a different result under the defaults. At 07:28 UTC on December 10, CoinGecko quoted SAMO at $0.00021657. Of 20 sampled pools, 17 fell below $25,000 in reported reserves. The other three each recorded fewer than five swaps in the preceding hour. The largest showed about $78,959 in reported reserves and recorded zero swaps. The sample yielded too little activity to calculate a separate Solana reference. [SAMO pool report](docs/samo.html)

On December 13, a follow-up compared two Orca pools for the same SAMO and USDC mints at finalized Solana slot 481055774. GeckoTerminal showed $31,893.33 for the Whirlpool whose vaults held 0.00000011 SAMO and 0.000114 USDC. The classic pool held about $75,089 in tokens at CoinGecko’s SAMO price and USDC at par. [Vault comparison](https://lucronn.github.io/solana-price-evidence/samo.html#vault-comparison) · [Captured data and offline verifier](docs/samo-vault-review.zip)

![USDT pool median compared with the CoinGecko market benchmark](docs/usdt-benchmark.png)

![The same USDT capture with insufficient qualifying venues](docs/usdt-sparse.png)
