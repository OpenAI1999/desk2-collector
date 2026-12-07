# PREREG: pre-registration of forward hypotheses

Registered: 2026-12-07 20:25 Europe/Rome (19:25 UTC), **before** any outcome from the forward data existed.
Only collector smoke-test rows (discarded, never analysed) had been seen. Research only. No trading.

**START** = `ts` of the first row of `data/*/runs.jsonl` in this repository's main branch (the first scheduled/dispatched run).
Only data with `ts >= START` is eligible. Historical data (including the earlier daily-data work on H-046b and H-091 that motivated these) is
**not** used for confirmation. Nothing may be computed on returns/outcomes before a hypothesis' earliest evaluation date; only
data-integrity checks (row counts, gaps, error rates) are allowed. One evaluation per hypothesis. Rules below are frozen: any change is a new
dated amendment and restarts that hypothesis' clock. A failed hypothesis is closed and logged, never retuned on the same data.

## Common standard (NEW2-strict, adapted to short forward samples)
- Family = the 5 primary tests below (P1-7d, P1-14d, P2-BTC, P2-ETH, P3). Family-wise BY/Holm **q <= 0.01** (both must hold; use the larger).
- Posterior P(mean net > 0) **>= 0.90** (Bayesian bootstrap, Dirichlet weights, over the clusters named per test).
- **>= 100,000** bootstrap/permutation runs (use 200,000), one-sided, test statistic = mean net return per cluster.
- "At least 60% of years positive" cannot apply to a few months of data: replaced by **>= 60% of calendar months with data positive and
  at least 3 months of data**; if fewer than 3 months exist at the earliest date, evaluation is postponed to month 3, no sooner.
- Net = after the costs stated per test. Cost sensitivity (x2 costs) is reported but does not rescue a failure.
- A pass is "forward-credible, unproven": it still needs a second independent period before any capital is considered.

## P1: new perp listing short drift (H-046b forward)
- **Mechanism.** Who: retail and momentum buyers chasing a listing, market makers with thin inventory, early-unlock holders. Why it persists: perps on
  new tokens can only be shorted by those who accept funding risk and thin books; borrow/short supply is limited so the post-listing premium is not
  quickly arbitraged. Vanishes when: venues list with pre-market price discovery, funding on new listings becomes prohibitively negative (shorts pay),
  or listings are dominated by squeezes (then it is a loss, which this test would show).
- **Universe.** Perps first seen by the collector after the bootstrap run (`boot=false` in `newlist.jsonl`, venues OKX and Hyperliquid), plus OKX
  perps with `listTime >= START` first observed at `age_h <= 1`. Instruments from the bootstrap run are excluded. Entry OI >= USD 100k at entry sample or the
  listing is skipped (logged).
- **Rule.** Short the perp at the first sample with `age_h >= 1`; close at the first sample with `age_h >= 168` (P1-7d) / `>= 336` (P1-14d). Hedge: long BTC perp, equal notional, same
  window (BTC price from `perp_top.jsonl`/premium file mid). Net return = -(P_exit/P_entry - 1) + (BTC_exit/BTC_entry - 1) + funding received on the short
  (integrate sampled funding: OKX rate per 8h, Hyperliquid per 1h, over sample gaps) - funding paid on the hedge - costs.
  A listing that disappears before exit is closed at last sample; delisting is counted as exit at last price.
- **Costs.** 25 bp per side on the listing leg (taker fee + slippage on a thin book), 5 bp per side on the BTC leg: 60 bp round trip. Short squeeze risk is included via actual path (no stops).
- **Cluster/test.** Cluster = listing calendar date (UTC); sign-flip permutation and Dirichlet bootstrap over cluster means.
- **Minimum sample.** >= 60 qualifying listings in >= 25 distinct listing dates, and >= 3 months of collection, and the last included listing must have completed its window.
  **Earliest evaluation: START + 3 months + 14 days** (about 2027-03-22 if START = 2026-12-08).

## P2: Coinbase premium extremes predict next-hours return (H-091 intraday)
- **Mechanism.** Who: US spot buyers/sellers (including ETF-related and institutional flow) who can only trade on Coinbase, vs. offshore USDT-funded leverage. Why persists: arbitrage between
  USD and USDT venues is capital/regulatory constrained (USD/USDT conversion, transfer times, banking cut-offs), so US demand pressure shows up as a premium before offshore prices
  fully absorb it. Vanishes when: ETF/institutional flow becomes fully arbitraged by a few fast desks, premium gets competed to < 1 bp, or flow reverses to a contrarian pattern.
- **Signal.** `p_t` = `prem_{A}_okx_bp` (Coinbase USD vs OKX USDT x OKX USDT/USD; use `prem_{A}_kraken_bp` if OKX missing). `z_t = (p_t - mean_7d) / sd_7d` over the trailing 7 days of collected samples only (needs >= 7 days: burn-in, trades start at START + 7 days).
- **Rule.** Decision grid: 00, 04, 08, 12, 16, 20 UTC (use the first sample within 10 min after the grid time). If `z >= +1.5` go long, `z <= -1.5` go short asset A on the
  Coinbase-USD price (executed on Coinbase mid at the sample), hold 4 hours, no overlapping position. P2-BTC uses A = BTC, P2-ETH uses A = ETH.
- **Costs.** 10 bp per side (20 bp round trip; assumes an advanced-tier account + spread); short side evaluated as a perp-equivalent with the same cost and funding ignored (funding over 4h is < 2 bp).
- **Cluster/test.** Stationary bootstrap (mean block 24 h) over the series of per-trade net returns by calendar day clusters, and a 200,000-shift circular permutation of the z series versus returns as the null.
- **Minimum sample.** >= 80 trades, >= 90 days after burn-in, >= 3 months of data. **Earliest evaluation: START + 97 days** (about 2027-03-15 if START = 2026-12-08).

## P3: extreme funding mean-reversion (market-neutral)
- **Mechanism.** Who: leveraged retail longs/shorts crowding one side of an alt perp; funding is the price of the crowding. Why persists: crowded positions are unwound by liquidation cascades and
  funding resets, not by arbitrageurs, because hedging the perp requires borrowing/shorting spot, which is costly for small caps. Vanishes when: funding becomes dynamic enough to clear
  continuously (shorter intervals/caps), or crowding persists (trend continuation), in which case it loses.
- **Universe.** Instruments in `perp_top.jsonl` (top 30 by 24h volume per venue, OKX and Hyperliquid), excluding BTC itself.
- **Signal.** `f8` = funding rate per 8h equivalent (OKX `fund`; Hyperliquid `fund` x 8). At 00:00, 08:00, 16:00 UTC (first sample within 30 min): `f8 >= +5 bp` => short the perp; `f8 <= -5 bp` => long the perp.
- **Rule.** Hedge each position with an opposite BTC perp position of equal notional on the same venue. Hold 24 hours. One position per instrument (skip signal if still open).
  Net = perp-leg return - BTC-leg return + funding received/paid on both legs (integrated from samples) - costs.
- **Costs.** 7 bp per leg per side (4 leg-sides = 28 bp round trip for each trade).
- **Cluster/test.** Cluster = signal timestamp (all signals at the same 8h slot are one cluster; cluster value = mean of its trades). Sign-flip permutation and Dirichlet bootstrap over clusters.
- **Minimum sample.** >= 120 clusters with at least one signal, >= 60 days, >= 3 months of data. **Earliest evaluation: START + 3 months** (about 2027-03-08 if START = 2026-12-08).

## Not claimed
Backtests are not proof. A pass is only forward-credible evidence; a fail or an unreached sample size is reported as such. If no hypothesis passes, report that.
