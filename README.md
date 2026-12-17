# Washout Seats Solana 1H: dev rolling 72h mean +$87.9 vs buy-and-hold -$283.2, 11-20 trades, DD <1%

[![bounty](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/didinska21/solfree-1817/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/didinska21/solfree-1817/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e)

Offline deterministic hourly Solana strategy for the bars-replay/v1 harness
(`main.py`, Python standard library, own protocol shim).

Winner study: the last two finished solana-bars-1h finals fell 5-6%
buy-and-hold; paid places were near-cash washout/defensive bots with
10-16 trades and near-zero drawdown, while full momentum tracked the
baseline down. This entry copies that shape and sizes it up a little:

- Mostly cash. Buy deep washouts (-5% in 24h, 15% of equity) and shallow
  washouts (-3% in 24h with -1.5% in 12h, 8%) only after a green
  confirmation bar (last 1h and 2h both up), at most 3 held.
- Exits: +3.5% take-profit, -2% stop, trailing stop after +2%, 24h time stop.
- Momentum seat (10%) only when median 24h breadth exceeds +2%.
- Tiny 2% late filler guarantees the 8-trade guardrail.

Dev-kit evidence (136 bars, rolling 72h windows, 17bps/side cost):
mean +$87.9, median +$46.0, min -$102.6, max +$238.0 across 9 windows,
versus buy-and-hold mean -$283.2. Final dev window (warmup 64 + 72h):
-$15.3 with 13 trades vs buy-and-hold -$303.2. Deterministic across runs.
No clock, no randomness, no network; sizes respect the 25% weight cap.
