# desk2-collector

**Research data collection only. No trading of any kind. No API keys, no secrets, no accounts.**

A scheduled GitHub Action (every ~10 minutes, best effort; GitHub may delay or skip runs) records public,
unauthenticated crypto market data that is not archived anywhere free, so hypotheses pre-registered in
[`PREREG.md`](PREREG.md) can be tested only on data collected after the start date.

| file (under `data/YYYY-MM-DD/`) | content |
|---|---|
| `premium.jsonl` | Coinbase BTC/ETH-USD vs OKX and Kraken USDT prices, USDT/USD, premium in bp |
| `perp_top.jsonl` | funding, open interest, price, 24h volume: top 30 perps by volume (+BTC, ETH) on OKX and Hyperliquid; written every 30 min |
| `newlist.jsonl` | every run: price, funding, OI of each perp listed in the last 14 days (OKX listTime, or first seen by this collector) |
| `listing_events.jsonl` | `new_listing` / `delisted_or_missing` events with first-seen timestamps |
| `depth.jsonl` | top-of-book spread and ±1% depth (USD) for BTC and ETH on OKX, Kraken, Coinbase (`covered_1pct` false = book snapshot too shallow) |
| `runs.jsonl` | per-source success/failure log |
| `data/state/instruments.json` | instrument first-seen registry |

Instruments present at the first run (`bootstrap: true`) are never counted as new listings.
All timestamps UTC. Failures are logged and never abort a run.
