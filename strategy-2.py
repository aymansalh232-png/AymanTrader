import time
import warnings

import numpy as np

import config

# ----------------------------------------------------------------------
# ARIMA-GARCH scalper (BTC/USD, 5-minute candles only)
#
#  1) ARIMA(p,d,q) forecasts the next 5M close.
#       expected_return = (predicted - current) / current
#       BUY  if expected_return >  THRESHOLD_LONG
#       SELL if expected_return < -THRESHOLD_SHORT
#  2) KAMA trend filter: BUY only if price > KAMA, SELL only if price < KAMA.
#  3) GARCH(1,1) volatility filter: the predicted volatility of the next
#       candle must be higher than the mean conditional volatility of the
#       last VOL_AVG_BARS candles.
#
#  Trade levels (this bot sends signals only, it does not execute orders):
#       SL  = MAX_DRAWDOWN_PCT % against the entry price
#       TP1 = TP_POINTS points from entry (1 point = 0.01 USD)
#       TP2 / TP3 = TP1 distance x TP2_MULT / TP3_MULT
#
#  All parameters below can be changed here (or from backtest.py with
#  "strategy:THRESHOLD_LONG=0.0003|KAMA_PERIOD=20").
# ----------------------------------------------------------------------
ARIMA_P = 1
ARIMA_D = 1
ARIMA_Q = 1
ARIMA_WINDOW = 500            # number of closed 5M candles used to fit the models
THRESHOLD_LONG = 0.0005       # 0.05 %
THRESHOLD_SHORT = 0.0005
VOL_AVG_BARS = 50
KAMA_PERIOD = 10
KAMA_FAST = 2
KAMA_SLOW = 30
TP_POINTS = 13.0
TP2_MULT = 3.0
TP3_MULT = 5.0
MAX_DRAWDOWN_PCT = 0.5        # "dynamic stop" distance in percent of the entry price

# used by backtest.py
BASE_TF = "5M"
NEEDS = ["5M"]
SNAP_BARS = {"5M": 520}
WARMUP = 520
EVAL_STEP = 6                 # backtest: evaluate every 6th candle (the models are slow)
MAX_HOLD_BARS = 288           # backtest: close after 24 hours if nothing was hit


# ----------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------
def kama_last(closes, period=10, fast=2, slow=30):
    """Kaufman Adaptive Moving Average, value at the last candle."""
    c = np.asarray(closes, dtype=float)
    n = len(c)
    if n <= period + 1:
        return None
    fs, ss = 2.0 / (fast + 1.0), 2.0 / (slow + 1.0)
    diffs = np.abs(np.diff(c))
    csum = np.concatenate(([0.0], np.cumsum(diffs)))
    kama = c[period - 1]
    for i in range(period, n):
        change = abs(c[i] - c[i - period])
        volatility = csum[i] - csum[i - period]     # sum of |diff| over the window
        er = change / volatility if volatility > 0 else 0.0
        sc = (er * (fs - ss) + ss) ** 2
        kama = kama + sc * (c[i] - kama)
    return float(kama)


def arima_forecast(closes):
    """Predicted next close from ARIMA(p,d,q)."""
    from statsmodels.tsa.arima.model import ARIMA

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ARIMA(np.asarray(closes, dtype=float), order=(ARIMA_P, ARIMA_D, ARIMA_Q))
        result = model.fit()
        return float(np.asarray(result.forecast(steps=1))[0])


def garch_volatility(closes):
    """(predicted volatility of the next candle, mean conditional volatility of the last VOL_AVG_BARS)."""
    from arch import arch_model

    closes = np.asarray(closes, dtype=float)
    returns = 100.0 * np.diff(np.log(closes))          # percent returns
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = arch_model(returns, mean="Constant", vol="GARCH", p=1, q=1)
        result = model.fit(disp="off", show_warning=False)
        forecast = result.forecast(horizon=1, reindex=False)
        predicted = float(np.sqrt(np.asarray(forecast.variance)[-1, 0]))
        avg = float(np.mean(np.asarray(result.conditional_volatility)[-VOL_AVG_BARS:]))
    return predicted, avg


# ----------------------------------------------------------------------
# Strategy entry point (same interface as the other strategies)
# ----------------------------------------------------------------------
def _wait(reasons, market, price, spread, score=0):
    return {
        "signal": "WAIT", "reasons": reasons, "market": market,
        "price": price, "spread_pips": spread, "score": score, "confidence": 0,
        "time": time.time(),
    }


def analyze(snap, bid, ask):
    spread = (ask - bid) / config.PIP
    price = (bid + ask) / 2.0
    c5 = snap.get("5M", [])

    if len(c5) < ARIMA_WINDOW:
        return _wait(["Not enough 5M candles (%d/%d)" % (len(c5), ARIMA_WINDOW)], [], price, spread)
    if spread > config.MAX_SPREAD_PIPS:
        return _wait(["Spread too high (%.2f %s)" % (spread, config.UNIT)], [], price, spread)

    closes = np.array([c["c"] for c in c5[-ARIMA_WINDOW:]], dtype=float)

    # ---- 1) ARIMA direction ----
    try:
        predicted = arima_forecast(closes)
    except Exception as e:
        return _wait(["ARIMA model failed: %s: %s" % (type(e).__name__, str(e)[:80])], [], price, spread)
    expected = (predicted - price) / price
    market = ["ARIMA forecast %.2f (expected return %+.4f%%)" % (predicted, expected * 100)]

    if expected > THRESHOLD_LONG:
        d = 1
    elif expected < -THRESHOLD_SHORT:
        d = -1
    else:
        return _wait(["ARIMA expected return %+.4f%% is inside the +/-%.4f%% threshold" % (expected * 100, THRESHOLD_LONG * 100)],
                     market, price, spread)

    # ---- 2) KAMA trend filter ----
    kama = kama_last(closes, KAMA_PERIOD, KAMA_FAST, KAMA_SLOW)
    if kama is None:
        return _wait(["KAMA not ready"], market, price, spread)
    market.append("KAMA(%d) %.2f | price %.2f" % (KAMA_PERIOD, kama, price))
    if d == 1 and not price > kama:
        return _wait(["ARIMA says BUY but price is below KAMA"], market, price, spread)
    if d == -1 and not price < kama:
        return _wait(["ARIMA says SELL but price is above KAMA"], market, price, spread)

    # ---- 3) GARCH volatility filter ----
    try:
        pred_vol, avg_vol = garch_volatility(closes)
    except Exception as e:
        return _wait(["GARCH model failed: %s: %s" % (type(e).__name__, str(e)[:80])], market, price, spread)
    vol_ratio = pred_vol / avg_vol if avg_vol > 0 else 0.0
    market.append("GARCH volatility %.4f vs average %.4f (x%.2f)" % (pred_vol, avg_vol, vol_ratio))
    if not pred_vol > avg_vol:
        return _wait(["ARIMA and KAMA agree but predicted volatility is not above its %d-candle average" % VOL_AVG_BARS],
                     market, price, spread)

    # ---- trade levels ----
    entry = ask if d == 1 else bid
    risk = entry * MAX_DRAWDOWN_PCT / 100.0
    tp1_dist = TP_POINTS * config.POINT
    r = lambda x: round(x, config.DIGITS)
    conf = 6
    if abs(expected) >= 2 * THRESHOLD_LONG:
        conf += 1
    if vol_ratio >= 1.2:
        conf += 1
    side = "bullish" if d == 1 else "bearish"
    return {
        "signal": "BUY" if d == 1 else "SELL",
        "price": price, "bid": bid, "ask": ask, "spread_pips": spread,
        "entry": r(entry), "sl": r(entry - d * risk),
        "tp1": r(entry + d * tp1_dist), "tp2": r(entry + d * tp1_dist * TP2_MULT), "tp3": r(entry + d * tp1_dist * TP3_MULT),
        "rr": tp1_dist / risk, "risk_pips": round(risk / config.PIP, 2),
        "score": conf, "confidence": min(10, conf),
        "quality": "ARIMA + KAMA + GARCH agree", "setup": "ARIMA-GARCH scalp (%s)" % side,
        "entry_type": "Market",
        "reasons": [
            "ARIMA(%d,%d,%d) expects %+.4f%% (threshold %.4f%%)" % (ARIMA_P, ARIMA_D, ARIMA_Q, expected * 100, THRESHOLD_LONG * 100),
            "Price %s KAMA(%d)" % ("above" if d == 1 else "below", KAMA_PERIOD),
            "GARCH volatility x%.2f of its %d-candle average" % (vol_ratio, VOL_AVG_BARS),
            "Stop = %.2f%% of entry, TP1 = %g points" % (MAX_DRAWDOWN_PCT, TP_POINTS),
        ],
        "market": market, "parts": [], "time": time.time(),
    }
