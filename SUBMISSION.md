# Long Tail Analytics submission draft

**Project name**

Solana Price Evidence

**One-line pitch**

See which Solana DEX pools support a token's reported USD price and when venue coverage is too thin to publish a reference.

**What role does CoinGecko API play?**

The report uses CoinGecko's top-pools endpoint for the token identifiers, provider-reported USD pool prices, reported reserves, DEX identifiers, and recent swap counts. It screens out inactive and thin pools, selects one pool for each qualifying DEX identifier, and compares their prices against an equally weighted median. The report includes the input thresholds and evidence for each selection.

**How does the project use Solana?**

The report takes a Solana mint address and matches it against both sides of returned onchain pools. Each evidence row links to the individual pool. The analysis is read-only.

## Before submitting

- Run both examples with a CoinGecko Pro or Demo key and use those outputs in the public demo. The existing screenshots are from the visibly attributed GeckoTerminal fallback.
- Add two to four screenshots or GIFs to the public README, including both a market with a reference and one with insufficient coverage.
- Supply a public GitHub URL, a live report or demo URL, and a public or unlisted video URL of up to three minutes.
- Submit under the entrant's Superteam profile with the entrant's X handle.

## Demo script

1. **The question.** “If I cite one price for this Solana token, how many venues actually support it?”
2. **Show the USDT report.** Point out the number of qualifying DEX labels, the median, and the range. Pick one pool from the ends of the chart and trace it to the row with its mint-side price, reserve and one-hour swaps. Explain that one pool per DEX label enters the median.
3. **Show a sparse sample.** If the current USDC snapshot qualifies fewer than three DEX labels, show how the report withholds the reference while preserving each pool row. Otherwise, re-render the capture at a stricter threshold and state the threshold shown on screen.
4. **Show reproduction.** Replay one saved capture without the network. Show that the report cites its provider, time, and source query.

[Analytics track and submission form](https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data)

[Complimentary Analyst access](https://tally.so/r/4arjxO)
