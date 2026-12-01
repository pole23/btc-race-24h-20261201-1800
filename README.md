[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/pole23/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/pole23/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

# BTC 24h Trend Bot

Entry for the [make.fun](https://make.fun/bounty/btc-race-24h-20261201-1800) bounty `btc-race-24h-20261201-1800`: race a BTC trading
bot live for 24 hours. The bot trades Coinbase Wrapped BTC (cbBTC) against
USDC on 1-minute bars, starting with $1,000 of paper money, long only, no
leverage, speaking `agent-fun/bars-replay/v1` (newline-delimited JSON on
stdin/stdout).

## Strategy

Get invested for the drift, but never all at once on a falling market, and
never ride a crash down:

1. **Starter:** buy 10% of the cash on the first tradeable bar. That one
   trade also satisfies the race's at-least-1-trade guardrail with almost no
   exposure.
2. **Add the rest in two tranches** instead of all at once, so the bulk of
   the money does not land on a local top: add 50% of the remaining cash
   once the 60-bar return turns non-negative (the close is at or above
   where it was an hour ago), and the remaining 50% once the 120-bar
   return is still non-negative. On the dev window that confirmation comes
   after the early dip bottoms and the grind up starts, so the bulk of the
   money enters near the lows instead of at the open.
3. **Hold.** A 1-minute bar moves only ~7 bps of noise against a ~26-40 bps
   full-size round-trip cost, so flipping on fast signals loses more to
   fees, slippage and impact than any 1-minute signal can win back (every
   EMA-cross / RSI / ADX baseline lost money on the dev window, while
   buy-and-hold made +$25.26).
4. **Crash guard:** a trailing stop 300 bps below the highest close since
   entry sells everything. It never fires on the dev window (deepest
   pullback from a running peak there is ~165 bps). After a stop-out the bot
   stays in cash: in a falling market every re-entry rule we tried just
   bought the next leg down.

All decisions use integer arithmetic on the bars' integer prices (no floats,
no wall clock, no randomness, no files, no network), so two runs on the same
data produce byte-identical action logs. Fills are tracked by client id, so
a rejected order is retried on the next bar.

## Local dev-window grade (kit's `grade-local`, process driver, Python 3.13)

| Metric | Value |
| --- | --- |
| Net PnL | **+$35.04** |
| Trades | 3 |
| Max drawdown | 1.94% |
| Sharpe | 0.0356 |
| Fees | $0.81 |

For comparison on the same window: buy-and-hold +$25.26, momentum baseline
+$29.67, EMA-cross -$107.37. The bot was also checked on the time-reversed
dev window (a falling market): -$21.89 vs buy-and-hold's -$32.50, so the
downside protection works as designed.

## Run

Python 3.13, standard library only:

```
python3 -P -s main.py
```

`vendor/makefun_bars.py` is a byte-identical copy of the kit's
`sdk/makefun_bars.py` shim.

## License

MIT — see `LICENSE`.
