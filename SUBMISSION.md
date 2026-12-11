# Long Tail Analytics submission draft

**Project name**

Solana Price Evidence

**One-line pitch**

Compare CoinGecko's market price with the Solana pools that support a local price reference.

**What role does CoinGecko API play?**

The market price and update time come from CoinGecko's contract market API for the exact mint. The tool calculates the difference between that benchmark and the Solana reference. It shows when stale market data or sparse pool coverage prevents the comparison. It supports CoinGecko's top-pools endpoint and the public GeckoTerminal pool feed, with each source named in the report.

**How does the project use Solana?**

The report takes a Solana mint address and matches it against both sides of returned onchain pools. Each evidence row links to the individual pool. The analysis is read-only.

## Before submitting

- Publish the project and serve `docs/index.html` as the live demo. It links to the strict USDT replay and a SAMO report using the default thresholds. All three reports carry source attribution.
- Supply a public GitHub URL, a live report or demo URL, and a public video URL for the narrated video built from the sample reports. The local video is at `docs/long-tail-demo.mp4`.
- Submit under the entrant's Superteam profile with the entrant's X handle.

## YouTube upload metadata

**Title:** Solana Price Evidence | CoinGecko Long-Tail Analytics Demo

**Description:**

Solana Price Evidence compares CoinGecko's contract-market benchmark with the eligible Solana DEX pools behind a local reference price. The report exposes liquidity, recent activity, DEX selection, source URLs, timestamps, and the cases where a sparse market should not produce a reference.

Live demo: https://lucronn.github.io/solana-price-evidence/

Source code: https://github.com/lucronn/solana-price-evidence

Built for the CoinGecko Long-Tail Analytics track with Solana mint-address and pool evidence.

## Demo script

1. **The question.** “If I cite one price for this Solana token, how many venues actually support it?”
2. **Show the USDT report.** Compare the CoinGecko market benchmark with the Solana reference. Pick one pool from the ends of the chart and trace it to the row with its mint-side price, reserve and one-hour swaps. Explain that one pool per DEX label enters the median.
3. **Show a sparse sample.** Replay the USDT snapshot with a $15 million reserve threshold. Only one DEX label qualifies. Show how the report withholds the Solana reference while preserving the CoinGecko benchmark and each pool row.
4. **Show reproduction.** Replay one saved capture without the network. Show that the report cites its provider, time, and source query.

[Analytics track and submission form](https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data)

[Complimentary Analyst access](https://tally.so/r/4arjxO)
