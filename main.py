"""BTC trend bot for make.fun btc-race-24h-20261201-1800 (agent-fun/bars-replay/v1).

Strategy, in one paragraph: get invested for the drift, but never all at once
on a falling market, and never ride a crash down. The bot buys 10% of its
$1,000 on the first tradeable bar (that one trade also satisfies the race's
at-least-1-trade guardrail with almost no exposure), then adds the remaining
cash in two tranches: half once the 60-bar return turns non-negative, i.e. the
close is at or above where it was an hour ago, and the other half once the
120-bar return is still non-negative an hour later. On the dev window the
first confirmation comes after the early dip bottoms and the grind up starts,
so the bulk of the money enters near the lows instead of at the open, and the
split means a recovery that fails within the hour costs half the exposure
instead of all of it. Once fully invested it simply holds, because a 1-minute
bar moves only ~7 bps of noise against a ~26-40 bps full-size round-trip
cost, so flipping on fast signals loses more to fees, slippage and impact
than any 1-minute signal can win back (verified on the dev window: every
EMA-cross / RSI / ADX baseline lost money, while buy-and-hold made +$25.26). One rule sits on top of the core hold:

* Crash guard: a trailing stop 300 bps below the highest close since entry
  sells everything. It never fires on the dev window (the deepest pullback
  from a running peak there is ~165 bps), so it costs nothing in a normal
  market; it only caps the damage if the unseen race window falls hard.
  After a stop-out the bot stays in cash for the rest of the window: in a
  falling market every re-entry rule we tried (new 60-bar high, trend
  re-confirmation) just bought the next leg down, so the bot does not
  re-enter. The worst case is then roughly the starter's 300 bps stop plus
  one stopped-out full position, instead of a buy-and-hold loss on the whole
  window.

All decisions use integer arithmetic on the bars' integer prices (no floats,
no wall clock, no randomness, no files, no network), so two runs on the same
data produce byte-identical action logs. Fills are tracked by client id, so a
rejected order is retried on the next bar instead of leaving the bot stuck.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
# Starter slice: 10% of cash on the first tradeable bar.
STARTER_NUM = 1
STARTER_DEN = 10
# Add the first half of the rest once the close is at or above the close this many bars ago.
TREND_BARS = 60
# Add the second half once the close is still at or above the close this many bars ago.
TREND2_BARS = 120
# Trailing stop: sell everything this many bps below the peak close since entry.
TRAIL_BPS = 300
MAX_SLIPPAGE_BPS = 100  # 1% past the close the order was decided on


class Bot:
    def __init__(self):
        # True once the starter buy has been sent (not necessarily filled).
        self.started = False
        # True once the first half of the remaining cash has been sent in.
        self.half = False
        # True once the rest of the cash has been sent in.
        self.full = False
        # True after a filled trailing-stop exit, for the rest of the window.
        self.out = False
        # Highest close since the current entry (micro-USDC per BTC).
        self.peak = None
        # Pending order client ids, awaiting their fill report.
        self.starter_pending = None
        self.add1_pending = None
        self.add2_pending = None
        self.stop_pending = None
        self._n = 0
        # Recent closes, oldest first (integers).
        self.hist = []

    def _cid(self, prefix):
        self._n += 1
        return "%s%d" % (prefix, self._n)

    def _settle_fills(self, batch):
        """Fold the previous batch's fill reports into the pending flags."""
        for fill in batch.get("fills", []):
            cid = fill.get("client_id")
            status = fill.get("status")
            if cid == self.starter_pending:
                self.starter_pending = None
                if status == "filled":
                    self.started = True
            elif cid == self.add1_pending:
                self.add1_pending = None
                if status == "filled":
                    self.half = True
            elif cid == self.add2_pending:
                self.add2_pending = None
                if status == "filled":
                    self.full = True
            elif cid == self.stop_pending:
                self.stop_pending = None
                if status == "filled":
                    self.out = True
                    self.peak = None

    def on_batch(self, state, batch):
        bar = None
        for b in batch["bars"]:
            if b["symbol"] == SYMBOL:
                bar = b
                break
        if bar is None:
            return []
        close = int(bar["c"])
        self.hist.append(close)
        if len(self.hist) > TREND2_BARS + 1:
            self.hist.pop(0)
        if state.warming_up:
            return []
        self._settle_fills(batch)

        held = state.positions.get(SYMBOL)
        qty = held.qty if held is not None else 0
        cash = state.cash

        if qty > 0:
            if self.peak is None or close > self.peak:
                self.peak = close
            # Crash guard: trailing stop below the peak since entry.
            if self.stop_pending is None and (self.peak - close) * 10000 >= TRAIL_BPS * self.peak:
                cid = self._cid("ts")
                self.stop_pending = cid
                self.add1_pending = None
                self.add2_pending = None
                return [{"side": "sell", "client_id": cid, "symbol": SYMBOL,
                         "qty": qty, "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            if self.stop_pending is not None:
                return []
            # Add in two tranches: half the remaining cash once the 60-bar
            # return is non-negative, the rest once the 120-bar return is
            # still non-negative. Splitting the add means a false dawn after
            # the dip costs half the exposure instead of all of it, and the
            # second tranche only goes in once the recovery has held for
            # another hour.
            if not self.full and cash > 0:
                if not self.half and self.add1_pending is None:
                    if len(self.hist) > TREND_BARS and close >= self.hist[-TREND_BARS - 1]:
                        cid = self._cid("a1")
                        self.add1_pending = cid
                        return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                                 "notional_quote_units": cash // 2,
                                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]
                elif self.half and self.add2_pending is None:
                    if len(self.hist) > TREND2_BARS and close >= self.hist[-TREND2_BARS - 1]:
                        cid = self._cid("a2")
                        self.add2_pending = cid
                        return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                                 "notional_quote_units": cash,
                                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # Flat: starter buy, or nothing.
        if self.out:
            return []
        if self.add1_pending is not None or self.add2_pending is not None or self.starter_pending is not None:
            return []
        if not self.started:
            # First tradeable bar: invest 10% of the cash.
            self.peak = close
            cid = self._cid("in")
            self.starter_pending = cid
            return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                     "notional_quote_units": cash * STARTER_NUM // STARTER_DEN,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        # Starter was rejected (or its fill not yet reported and settled as
        # rejected above): retry it on the next bar.
        if not self.full and cash > 0:
            self.peak = close
            cid = self._cid("in")
            self.starter_pending = cid
            return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                     "notional_quote_units": cash * STARTER_NUM // STARTER_DEN,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []


makefun_bars.run(Bot().on_batch)
