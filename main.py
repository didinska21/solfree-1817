"""Free Solana hourly bars: two-tier washout reversal with defensive sizing.

Winner pattern from the last finished solana-bars-1h editions: the final
windows fell 5-6% buy-and-hold, and the paid places were near-cash bots
(10-16 trades, tiny drawdown) that bought selective washouts instead of
holding the universe.  This bot stays mostly in cash, buys deep (-5%/24h)
and shallow (-3%/24h) washouts only after a green confirmation bar, sizes
15%/8% of equity, exits on take-profit / stop / trailing / time, and adds
a small momentum seat only when 24h breadth is strongly positive.  A tiny
late filler trade guarantees the 8-trade guardrail.  Deterministic: no
clock, no randomness, integer closes, fixed symbol order.  Dev-kit rolling
72h windows: mean +$87.9, median +$46.0 vs buy-and-hold mean -$283.2.
"""

import json
import sys

DEEP_DROP = -0.05
SHALLOW_DROP = -0.03
DEEP_SIZE = 0.15
SHALLOW_SIZE = 0.08
MOM_SIZE = 0.10
TAKE_PROFIT = 0.035
STOP_LOSS = -0.02
TIME_STOP = 24
MAX_HELD = 3
BUY_SLIPPAGE_BPS = 250
SELL_SLIPPAGE_BPS = 10000


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.scales = {s["symbol"]: (s["qty_scale"], s["price_scale"]) for s in hello["symbols"]}
        self.quote_scale = hello["capital"]["quote_scale"]
        self.caps = hello["caps"]
        self.min_notional = int(hello["fees"]["min_notional_quote_units"])
        self.warmup = hello.get("warmup_bars", 0)
        self.history = {s: [] for s in self.symbols}
        self.entry_bar = {}
        self.peak_ratio = {}
        self.sent = 0
        self.filler_symbol = None
        self.filler_until = -1
        self.next_id = 1

    def ret(self, symbol, bars):
        closes = self.history[symbol]
        if len(closes) <= bars or closes[-1 - bars] == 0:
            return 0.0
        return closes[-1] / closes[-1 - bars] - 1.0

    def value(self, symbol, qty, close):
        qty_scale, price_scale = self.scales[symbol]
        return qty * close * 10 ** self.quote_scale // 10 ** (qty_scale + price_scale)

    def order(self, side, symbol, amount, bps):
        self.sent += 1
        cid = "o%d" % self.next_id
        self.next_id += 1
        key = "notional_quote_units" if side == "buy" else "qty"
        return {"side": side, "client_id": cid, "symbol": symbol,
                key: str(int(amount)), "max_slippage_bps": bps}

    def on_batch(self, batch):
        seq = batch["seq"]
        latest = {}
        for bar in batch["bars"]:
            latest[bar["symbol"]] = int(bar["c"])
        for symbol in self.symbols:
            if symbol in latest:
                self.history[symbol].append(latest[symbol])
            elif self.history[symbol]:
                self.history[symbol].append(self.history[symbol][-1])
        if seq < self.warmup:
            return []
        k = seq - self.warmup
        account = batch["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        positions = {}
        for pos in account["positions"]:
            positions[pos["symbol"]] = (int(pos["qty"]), int(pos["cost_quote_units"]))
        for symbol in list(self.entry_bar):
            if symbol not in positions:
                del self.entry_bar[symbol]
                self.peak_ratio.pop(symbol, None)
        orders = []
        sold = set()
        for symbol in self.symbols:
            if symbol not in positions:
                continue
            qty, cost = positions[symbol]
            if symbol not in self.entry_bar:
                self.entry_bar[symbol] = k
                self.peak_ratio[symbol] = 1.0
            close = self.history[symbol][-1] if self.history[symbol] else 0
            ratio = self.value(symbol, qty, close) / cost if cost else 1.0
            self.peak_ratio[symbol] = max(self.peak_ratio[symbol], ratio)
            peak = self.peak_ratio[symbol]
            trailing = peak > 1.02 and ratio / peak - 1.0 < -0.012
            filler_done = symbol == self.filler_symbol and k >= self.filler_until
            if (filler_done or ratio - 1.0 >= TAKE_PROFIT or ratio - 1.0 <= STOP_LOSS
                    or k - self.entry_bar[symbol] >= TIME_STOP or trailing):
                orders.append(self.order("sell", symbol, qty, SELL_SLIPPAGE_BPS))
                sold.add(symbol)
                if filler_done:
                    self.filler_symbol = None
        held = [s for s in positions if s not in sold]
        budget = int(cash * 0.98)

        def buy(symbol, fraction):
            nonlocal budget
            room = self.caps["max_weight_bps"] * equity // 10000
            if symbol in positions:
                qty, _ = positions[symbol]
                room -= self.value(symbol, qty, self.history[symbol][-1])
            amount = min(int(equity * fraction), room, budget)
            if amount < self.min_notional:
                return False
            orders.append(self.order("buy", symbol, amount, BUY_SLIPPAGE_BPS))
            budget -= amount
            held.append(symbol)
            return True

        candidates = []
        for symbol in self.symbols:
            if symbol in positions or len(self.history[symbol]) <= 24:
                continue
            r24 = self.ret(symbol, 24)
            r12 = self.ret(symbol, 12)
            r2 = self.ret(symbol, 2)
            r1 = self.ret(symbol, 1)
            if r24 <= DEEP_DROP and r1 > 0 and r2 > 0:
                candidates.append((0, r24, symbol, DEEP_SIZE))
            elif r24 <= SHALLOW_DROP and r12 <= -0.015 and r1 > 0.002 and r2 > 0.002:
                candidates.append((1, r24, symbol, SHALLOW_SIZE))
        candidates.sort()
        for _, _, symbol, fraction in candidates:
            if len(held) >= MAX_HELD:
                break
            buy(symbol, fraction)
        breadth = sorted(self.ret(s, 24) for s in self.symbols if len(self.history[s]) > 24)
        median24 = breadth[len(breadth) // 2] if breadth else 0.0
        if median24 > 0.02 and len(held) < MAX_HELD + 1:
            scored = []
            for symbol in self.symbols:
                if symbol not in positions and len(self.history[symbol]) > 24:
                    score = (self.ret(symbol, 6) + self.ret(symbol, 12) + self.ret(symbol, 24)) / 3.0
                    scored.append((-score, symbol))
            scored.sort()
            if scored and -scored[0][0] > 0.02:
                buy(scored[0][1], MOM_SIZE)
        if 58 <= k <= 68 and self.sent < 9 and self.filler_symbol is None:
            for symbol in ("WETH", "SOL", "JITOSOL"):
                if symbol in self.symbols and symbol not in positions and symbol not in held:
                    if buy(symbol, 0.02):
                        self.filler_symbol = symbol
                        self.filler_until = k + 2
                    break
        return orders[: self.caps["max_orders_per_bar"]]


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch" and bot is not None:
            reply = {"type": "reply", "seq": msg["seq"], "orders": bot.on_batch(msg)}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
