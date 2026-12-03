import time

import config
from market_engine import atr_last, ema_last

PIP = config.PIP

# ----------------------------------------------------------------------
# Donchian breakout on 4H candles (built from the 1H candles), trend filter
#   BUY : 4H close > highest high of the previous DONCHIAN_PERIOD 4H candles
#         and 4H close > EMA(EMA_PERIOD) of 4H closes
#   SELL: mirror
#   SL  : SL_ATR x ATR(14) on 4H
#   TP1 : TP1_R x risk (closes 50%), TP2: TP2_R x risk (rest)
# Signals only right after a 4H candle closes (00/04/08/12/16/20 UTC).
# ----------------------------------------------------------------------
BASE_TF = "1H"                 # used by backtest.py
NEEDS = ["1H"]
SNAP_BARS = {"1H": 700}
WARMUP = 700
MAX_HOLD_BARS = 24 * 15        # 15 days (in base-timeframe bars)

DONCHIAN_PERIOD = 55
EMA_PERIOD = 100
SL_ATR = 2.0
TP1_R = 2.0
TP2_R = 4.0
TP3_R = 6.0
ENTRY_WINDOW_SECONDS = 900


def to_h4(c1h):
    groups = {}
    for c in c1h:
        k = c["t"] // 14400 * 14400
        g = groups.get(k)
        if g is None:
            groups[k] = {"t": k, "o": c["o"], "h": c["h"], "l": c["l"], "c": c["c"], "n": 1}
        else:
            g["h"] = max(g["h"], c["h"])
            g["l"] = min(g["l"], c["l"])
            g["c"] = c["c"]
            g["n"] += 1
    return [groups[k] for k in sorted(groups) if groups[k]["n"] >= 2]


def _wait(reasons, market, price, spread):
    return {
        "signal": "WAIT", "reasons": reasons, "market": market,
        "price": price, "spread_pips": spread, "score": 0, "confidence": 0,
        "time": time.time(),
    }


def analyze(snap, bid, ask):
    spread = (ask - bid) / PIP
    price = (bid + ask) / 2.0
    c1h = snap.get("1H", [])

    need = max(DONCHIAN_PERIOD + 2, EMA_PERIOD + 2, 20) * 4
    if len(c1h) < need:
        return _wait(["Not enough 1H candles (%d/%d)" % (len(c1h), need)], [], price, spread)

    last1h = c1h[-1]
    if (last1h["t"] // 3600) % 4 != 3:
        return _wait(["Waiting for the next 4H candle close"], [], price, spread)

    h4_close = last1h["t"] + 3600
    c5 = snap.get("5M") or []
    now = c5[-1]["t"] + 300 if c5 else h4_close
    if now - h4_close > ENTRY_WINDOW_SECONDS:
        return _wait(["4H candle closed %d min ago - entry window passed" % ((now - h4_close) // 60)], [], price, spread)

    h4 = to_h4(c1h)
    if len(h4) < max(DONCHIAN_PERIOD + 1, EMA_PERIOD + 1, 15):
        return _wait(["Not enough 4H candles"], [], price, spread)

    last = h4[-1]
    window = h4[-1 - DONCHIAN_PERIOD:-1]
    upper = max(c["h"] for c in window)
    lower = min(c["l"] for c in window)
    ema = ema_last([c["c"] for c in h4], EMA_PERIOD)
    atr = atr_last(h4, 14)
    if ema is None or not atr:
        return _wait(["Indicators not ready"], [], price, spread)

    trend = "bullish" if last["c"] > ema else "bearish"
    market = [
        "4H %s (close vs EMA%d)" % (trend, EMA_PERIOD),
        "Donchian(%d): high %.5f / low %.5f" % (DONCHIAN_PERIOD, upper, lower),
        "4H close %.5f" % last["c"],
    ]

    d = 0
    if last["c"] > upper and last["c"] > ema:
        d = 1
    elif last["c"] < lower and last["c"] < ema:
        d = -1
    if d == 0:
        return _wait(["No %d-candle 4H breakout in the trend direction" % DONCHIAN_PERIOD], market, price, spread)
    if spread > config.MAX_SPREAD_PIPS:
        return _wait(["Spread too high (%.1f pips)" % spread], market, price, spread)

    entry = ask if d == 1 else bid
    risk = SL_ATR * atr
    r = lambda x: round(x, config.DIGITS)
    word = "high" if d == 1 else "low"
    return {
        "signal": "BUY" if d == 1 else "SELL",
        "price": price, "bid": bid, "ask": ask, "spread_pips": spread,
        "entry": r(entry), "sl": r(entry - d * risk),
        "tp1": r(entry + d * risk * TP1_R), "tp2": r(entry + d * risk * TP2_R), "tp3": r(entry + d * risk * TP3_R),
        "rr": TP2_R, "risk_pips": round(risk / PIP, 1),
        "score": 7, "confidence": 7,
        "quality": "4H Donchian breakout", "setup": "%d-candle 4H %s breakout" % (DONCHIAN_PERIOD, word),
        "entry_type": "Breakout",
        "reasons": ["4H close broke the %d-candle %s" % (DONCHIAN_PERIOD, word),
                    "Trend filter: close %s EMA%d" % ("above" if d == 1 else "below", EMA_PERIOD),
                    "SL = %.1f x ATR(14) on 4H" % SL_ATR],
        "market": market, "parts": [], "time": time.time(),
    }
