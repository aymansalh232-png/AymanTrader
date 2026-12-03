import time

import config
from market_engine import atr_last, ema_last

PIP = config.PIP
MAX_SCORE = 13


def pips(v):
    return v / PIP


def body(c):
    return abs(c["c"] - c["o"])


def rng(c):
    return max(c["h"] - c["l"], 1e-9)


def avg_body(cands, n=30):
    s = cands[-n:]
    return sum(body(c) for c in s) / len(s) if s else 0.0


# ------------------------------------------------------------------
# Swings / structure
# ------------------------------------------------------------------
def find_swings(cands, n=2):
    highs, lows = [], []
    for i in range(n, len(cands) - n):
        h, l = cands[i]["h"], cands[i]["l"]
        if all(h > cands[j]["h"] for j in range(i - n, i)) and all(
            h >= cands[j]["h"] for j in range(i + 1, i + n + 1)
        ):
            highs.append((i, h))
        if all(l < cands[j]["l"] for j in range(i - n, i)) and all(
            l <= cands[j]["l"] for j in range(i + 1, i + n + 1)
        ):
            lows.append((i, l))
    return highs, lows


def market_structure(cands, n=2, lookback=8):
    """Trend from swing sequence (HH/HL, LH/LL) + recent BOS / CHOCH (MSS)."""
    res = {"trend": "range", "event": None, "labels": ""}
    if len(cands) < 15:
        return res
    sh, sl = find_swings(cands, n)
    if len(sh) < 2 or len(sl) < 2:
        return res

    hh = sh[-1][1] > sh[-2][1]
    hl = sl[-1][1] > sl[-2][1]
    if hh and hl:
        trend = "bull"
    elif (not hh) and (not hl):
        trend = "bear"
    else:
        trend = "range"
    res["trend"] = trend
    res["labels"] = ("HH" if hh else "LH") + "/" + ("HL" if hl else "LL")

    last_h_i, last_h = sh[-1]
    last_l_i, last_l = sl[-1]
    event = None
    for j in range(max(0, len(cands) - lookback), len(cands)):
        c = cands[j]["c"]
        if j > last_h_i and c > last_h:
            event = "CHOCH_UP" if trend == "bear" else "BOS_UP"
        elif j > last_l_i and c < last_l:
            event = "CHOCH_DOWN" if trend == "bull" else "BOS_DOWN"
    res["event"] = event
    return res


def event_dir(event):
    if event in ("BOS_UP", "CHOCH_UP"):
        return 1
    if event in ("BOS_DOWN", "CHOCH_DOWN"):
        return -1
    return 0


# ------------------------------------------------------------------
# Liquidity
# ------------------------------------------------------------------
def liquidity_levels(c5, c15, c1h):
    highs, lows = [], []
    tol = config.EQUAL_LEVEL_TOL_PIPS * PIP

    for tf_name, cands in (("5M", c5[-80:]), ("15M", c15[-80:])):
        sh, sl = find_swings(cands, 2)
        for i, p in sh:
            highs.append({"p": p, "t": cands[i]["t"], "src": "%s Previous High" % tf_name, "tf": tf_name})
        for i, p in sl:
            lows.append({"p": p, "t": cands[i]["t"], "src": "%s Previous Low" % tf_name, "tf": tf_name})

    # Equal highs / lows from 5M swings
    sh5, sl5 = find_swings(c5[-80:], 2)
    base = c5[-80:]
    for k in range(1, len(sh5)):
        (i1, p1), (i2, p2) = sh5[k - 1], sh5[k]
        if abs(p1 - p2) <= tol:
            highs.append({"p": max(p1, p2), "t": base[i2]["t"], "src": "Equal Highs", "tf": "5M"})
    for k in range(1, len(sl5)):
        (i1, p1), (i2, p2) = sl5[k - 1], sl5[k]
        if abs(p1 - p2) <= tol:
            lows.append({"p": min(p1, p2), "t": base[i2]["t"], "src": "Equal Lows", "tf": "5M"})

    # Previous day high / low from 1H
    if c1h:
        last_day = c1h[-1]["t"] // 86400
        prev = [c for c in c1h if c["t"] // 86400 < last_day]
        if prev:
            pd_day = prev[-1]["t"] // 86400
            day_c = [c for c in prev if c["t"] // 86400 == pd_day]
            end_t = (pd_day + 1) * 86400
            highs.append({"p": max(c["h"] for c in day_c), "t": end_t, "src": "Previous Day High", "tf": "1H"})
            lows.append({"p": min(c["l"] for c in day_c), "t": end_t, "src": "Previous Day Low", "tf": "1H"})

    return {"highs": highs, "lows": lows}


def _priority(src):
    if src.startswith("Equal"):
        return 0
    if src.startswith("Previous Day"):
        return 1
    return 2


def detect_sweep(c5, levels, d, lookback=12):
    """d=1: sell-side liquidity swept (bullish). d=-1: buy-side swept (bearish)."""
    pool = sorted(levels["lows"] if d == 1 else levels["highs"], key=lambda lv: _priority(lv["src"]))
    recent = c5[-lookback:]
    min_depth = 0.3 * PIP
    for k in range(len(recent) - 1, -1, -1):
        cd = recent[k]
        for lv in pool:
            if lv["t"] > cd["t"] - 600:
                continue
            if d == 1 and cd["l"] < lv["p"] - min_depth and cd["c"] > lv["p"]:
                extreme = min(c["l"] for c in recent[k:])
                return {"level": lv["p"], "src": lv["src"], "extreme": extreme, "bars_ago": len(recent) - 1 - k}
            if d == -1 and cd["h"] > lv["p"] + min_depth and cd["c"] < lv["p"]:
                extreme = max(c["h"] for c in recent[k:])
                return {"level": lv["p"], "src": lv["src"], "extreme": extreme, "bars_ago": len(recent) - 1 - k}
    return None


# ------------------------------------------------------------------
# ICT / SMC zones
# ------------------------------------------------------------------
def find_fvgs(cands, lookback=40):
    out = []
    for i in range(max(2, len(cands) - lookback), len(cands)):
        a, c = cands[i - 2], cands[i]
        if c["l"] > a["h"] and (c["l"] - a["h"]) >= 0.5 * PIP:
            lo, hi = a["h"], c["l"]
            if not any(x["c"] < lo for x in cands[i + 1:]):
                out.append({"dir": 1, "lo": lo, "hi": hi, "kind": "FVG"})
        elif c["h"] < a["l"] and (a["l"] - c["h"]) >= 0.5 * PIP:
            lo, hi = c["h"], a["l"]
            if not any(x["c"] > hi for x in cands[i + 1:]):
                out.append({"dir": -1, "lo": lo, "hi": hi, "kind": "FVG"})
    return out


def find_order_blocks(cands, avg, lookback=40):
    out = []
    if avg <= 0:
        return out
    for i in range(max(1, len(cands) - lookback), len(cands)):
        c, p = cands[i], cands[i - 1]
        if body(c) < 1.5 * avg:
            continue
        if c["c"] > c["o"] and p["c"] < p["o"] and c["c"] > p["h"]:
            if not any(x["c"] < p["l"] for x in cands[i + 1:]):
                out.append({"dir": 1, "lo": p["l"], "hi": p["h"], "kind": "Order Block"})
        elif c["c"] < c["o"] and p["c"] > p["o"] and c["c"] < p["l"]:
            if not any(x["c"] > p["h"] for x in cands[i + 1:]):
                out.append({"dir": -1, "lo": p["l"], "hi": p["h"], "kind": "Order Block"})
    return out


def zone_near(z, price, atr):
    if z["dir"] == 1:
        return z["lo"] - 0.5 * atr <= price <= z["hi"] + 1.0 * atr
    return z["lo"] - 1.0 * atr <= price <= z["hi"] + 0.5 * atr


def find_displacement(c5, d, avg, atr, lookback=6):
    """Strong impulsive candle in direction d within the last `lookback` candles."""
    for k in range(1, min(lookback, len(c5)) + 1):
        c = c5[-k]
        b, r = body(c), rng(c)
        if b >= 1.5 * avg and b >= 0.8 * atr and b >= 0.6 * r:
            if d == 1 and c["c"] > c["o"]:
                return k
            if d == -1 and c["c"] < c["o"]:
                return k
    return None


# ------------------------------------------------------------------
# Price action
# ------------------------------------------------------------------
def pa_dir(cands, d, avg, window):
    n = len(cands)
    for k in range(1, window + 1):
        if n - k - 1 < 0:
            break
        c, p = cands[n - k], cands[n - k - 1]
        b, r = body(c), rng(c)
        if r < 1.0 * PIP:
            continue
        upper = c["h"] - max(c["o"], c["c"])
        lower = min(c["o"], c["c"]) - c["l"]
        bull, bear = c["c"] > c["o"], c["c"] < c["o"]
        if d == 1:
            if bull and p["c"] < p["o"] and c["c"] > p["o"] and c["o"] <= p["c"]:
                return "Bullish Engulfing"
            if lower >= 2 * max(b, 0.1 * PIP) and lower >= 0.5 * r and c["c"] >= c["l"] + 0.5 * r:
                return "Bullish Rejection"
            if bull and b >= 0.6 * r and b >= 1.2 * avg:
                return "Strong Bullish Candle"
        else:
            if bear and p["c"] > p["o"] and c["c"] < p["o"] and c["o"] >= p["c"]:
                return "Bearish Engulfing"
            if upper >= 2 * max(b, 0.1 * PIP) and upper >= 0.5 * r and c["c"] <= c["h"] - 0.5 * r:
                return "Bearish Rejection"
            if bear and b >= 0.6 * r and b >= 1.2 * avg:
                return "Strong Bearish Candle"
    return None


def confirm_1m(c1, d, avg1):
    name = pa_dir(c1, d, avg1, 3)
    if name:
        return name
    if len(c1) >= 7:
        if d == 1 and c1[-1]["c"] > max(c["h"] for c in c1[-6:-1]):
            return "1M Micro BOS Up"
        if d == -1 and c1[-1]["c"] < min(c["l"] for c in c1[-6:-1]):
            return "1M Micro BOS Down"
    return None


# ------------------------------------------------------------------
# Context
# ------------------------------------------------------------------
def build_context(snap, bid, ask):
    need = {"1M": 30, "5M": 60, "15M": 60, "1H": 55}
    for tf, n in need.items():
        have = len(snap.get(tf, []))
        if have < n:
            return None, "Not enough %s candles (%d/%d)" % (tf, have, n)

    c1, c5, c15, c1h = snap["1M"], snap["5M"], snap["15M"], snap["1H"]
    price = (bid + ask) / 2.0
    atr5 = atr_last(c5, 14)
    atr1 = atr_last(c1, 14)
    atr15 = atr_last(c15, 14)
    if not atr5 or not atr15 or not atr1:
        return None, "ATR not available"

    h1c = [c["c"] for c in c1h]
    ema20 = ema_last(h1c, 20)
    ema50 = ema_last(h1c, 50)
    if ema20 is None or ema50 is None:
        return None, "EMA not available"

    avg5 = avg_body(c5)
    avg1 = avg_body(c1)
    levels = liquidity_levels(c5, c15, c1h)

    sh5, sl5 = find_swings(c5, 2)
    start5 = len(c5) - 60
    swings5 = ([(i, p) for i, p in sh5 if i >= start5], [(i, p) for i, p in sl5 if i >= start5])

    fvgs = find_fvgs(c5)
    obs = find_order_blocks(c5, avg5)

    r15 = c15[-40:]
    hi15, lo15 = max(c["h"] for c in r15), min(c["l"] for c in r15)
    pd_pos = (price - lo15) / (hi15 - lo15) if hi15 > lo15 else 0.5

    ctx = {
        "bid": bid, "ask": ask, "price": price, "spread": (ask - bid) / PIP,
        "c1": c1, "c5": c5, "c15": c15, "c1h": c1h,
        "atr1": atr1, "atr5": atr5, "atr15": atr15,
        "ema20": ema20, "ema50": ema50, "h1_close": h1c[-1],
        "h1s": market_structure(c1h, 2, 6),
        "s15": market_structure(c15, 2, 8),
        "s5": market_structure(c5, 2, 8),
        "levels": levels, "swings5": swings5,
        "zones": fvgs + obs,
        "pd_pos": pd_pos,
        "sweep": {1: detect_sweep(c5, levels, 1), -1: detect_sweep(c5, levels, -1)},
        "disp": {1: find_displacement(c5, 1, avg5, atr5), -1: find_displacement(c5, -1, avg5, atr5)},
        "pa5": {1: pa_dir(c5, 1, avg5, 3), -1: pa_dir(c5, -1, avg5, 3)},
        "conf1": {1: confirm_1m(c1, 1, avg1), -1: confirm_1m(c1, -1, avg1)},
    }
    return ctx, None


def h1_bias(ctx):
    up = ctx["ema20"] > ctx["ema50"] and ctx["h1_close"] > ctx["ema50"]
    dn = ctx["ema20"] < ctx["ema50"] and ctx["h1_close"] < ctx["ema50"]
    if up:
        return "bullish"
    if dn:
        return "bearish"
    return "neutral"


# ------------------------------------------------------------------
# Trade plan: entry / SL / TP / RR
# ------------------------------------------------------------------
def build_plan(d, ctx):
    bid, ask, atr5 = ctx["bid"], ctx["ask"], ctx["atr5"]
    entry = ask if d == 1 else bid
    c5 = ctx["c5"]
    buf = max(0.5 * PIP, 0.2 * atr5)
    sweep = ctx["sweep"][d]
    sh, sl_ = ctx["swings5"]

    if sweep:
        inval = sweep["extreme"]
    elif d == 1:
        cands = [p for _, p in sl_ if p < entry - PIP]
        inval = max(cands) if cands else min(c["l"] for c in c5[-10:])
    else:
        cands = [p for _, p in sh if p > entry + PIP]
        inval = min(cands) if cands else max(c["h"] for c in c5[-10:])

    sl = inval - buf if d == 1 else inval + buf
    risk = d * (entry - sl)
    if risk < config.MIN_SL_PIPS * PIP:
        risk = config.MIN_SL_PIPS * PIP
        sl = entry - d * risk
    if risk > config.MAX_SL_PIPS * PIP:
        return None, "SL too wide (%.1f pips)" % pips(risk)

    pool = ctx["levels"]["highs"] if d == 1 else ctx["levels"]["lows"]
    dists = sorted(d * (lv["p"] - entry) for lv in pool if d * (lv["p"] - entry) > 0.5 * PIP)
    ded = []
    for x in dists:
        if not ded or x - ded[-1] > 0.5 * PIP:
            ded.append(x)
    dists = ded

    if dists and dists[0] / risk < config.MIN_FIRST_TARGET_R:
        return None, "RR too low (nearest liquidity %.1f pips vs risk %.1f)" % (pips(dists[0]), pips(risk))

    r1 = 1.0
    c2 = [x / risk for x in dists if x / risk >= 1.8]
    r2 = min(c2[0], 3.0) if c2 else 2.0
    c3 = [x / risk for x in dists if x / risk >= r2 + 0.5]
    r3 = min(c3[0], 4.5) if c3 else r2 + 1.0
    if r3 < r2 + 0.5:
        r3 = r2 + 0.5

    plan = {
        "entry": round(entry, config.DIGITS),
        "sl": round(sl, config.DIGITS),
        "tp1": round(entry + d * risk * r1, config.DIGITS),
        "tp2": round(entry + d * risk * r2, config.DIGITS),
        "tp3": round(entry + d * risk * r3, config.DIGITS),
        "rr": round(r2, 1),
        "risk_pips": round(pips(risk), 1),
    }
    return plan, None


# ------------------------------------------------------------------
# Scoring
# ------------------------------------------------------------------
def evaluate(d, ctx):
    side = "bullish" if d == 1 else "bearish"
    parts, reasons, setup = [], [], []
    score = 0

    # 1) HTF trend (+2)
    ema_ok = (
        (ctx["ema20"] > ctx["ema50"] and ctx["h1_close"] > ctx["ema50"]) if d == 1
        else (ctx["ema20"] < ctx["ema50"] and ctx["h1_close"] < ctx["ema50"])
    )
    h1s = ctx["h1s"]
    h1_struct_ok = (h1s["trend"] == ("bull" if d == 1 else "bear")) or event_dir(h1s["event"]) == d
    htf = int(ema_ok) + int(h1_struct_ok)
    score += htf
    parts.append(("HTF Trend", htf))
    if htf >= 1:
        reasons.append("1H %s" % side)

    # 2) Market structure 15M (+2)
    s15 = ctx["s15"]
    ms = 0
    if s15["trend"] == ("bull" if d == 1 else "bear"):
        ms += 1
    ev = event_dir(s15["event"])
    if ev == d:
        ms += 1
    score += ms
    parts.append(("Market Structure", ms))
    if ms:
        label = "15M %s structure" % side
        if ev == d:
            label += " (%s)" % s15["event"].replace("_", " ")
            setup.append("%s %s" % (side.capitalize(), "MSS" if "CHOCH" in s15["event"] else "BOS"))
        reasons.append(label)

    # 3) Liquidity (+2)
    sweep = ctx["sweep"][d]
    liq = 0
    if sweep:
        liq = 2
        reasons.append("5M liquidity sweep (%s)" % sweep["src"])
        setup.insert(0, "Liquidity Sweep")
    else:
        pool = ctx["levels"]["lows"] if d == 1 else ctx["levels"]["highs"]
        if any(abs(lv["p"] - ctx["price"]) <= 1.0 * ctx["atr5"] for lv in pool if lv["src"].startswith(("Equal", "Previous Day"))):
            liq = 1
            reasons.append("Price near %s liquidity" % ("sell-side" if d == 1 else "buy-side"))
    score += liq
    parts.append(("Liquidity", liq))

    # 4) FVG / Order Block (+1)
    zone = None
    for z in ctx["zones"]:
        if z["dir"] == d and zone_near(z, ctx["price"], ctx["atr5"]):
            zone = z
            if z["kind"] == "Order Block":
                break
    zp = 1 if zone else 0
    score += zp
    parts.append(("FVG/OB", zp))
    if zone:
        setup.append(zone["kind"])
        reasons.append("5M %s %s" % (side, zone["kind"]))

    # 5) Premium / Discount (+1)
    pos = ctx["pd_pos"]
    pdp = 1 if ((d == 1 and pos <= 0.5) or (d == -1 and pos >= 0.5)) else 0
    score += pdp
    parts.append(("Premium/Discount", pdp))
    if pdp:
        reasons.append("Price in %s" % ("discount" if d == 1 else "premium"))

    # 6) Price action (+2): 1M confirmation + 5M pattern
    pa = 0
    conf = ctx["conf1"][d]
    if conf:
        pa += 1
        reasons.append("1M confirmation (%s)" % conf)
    p5 = ctx["pa5"][d]
    if p5:
        pa += 1
        reasons.append("5M %s" % p5)
    score += pa
    parts.append(("Price Action", pa))

    # 7) Impulse / displacement (+1)
    disp = 1 if ctx["disp"][d] else 0
    score += disp
    parts.append(("Impulse", disp))
    if disp:
        setup.append("Displacement")
        reasons.append("5M %s displacement" % side)

    # 8) Spread (+1)
    spread_pts = 1 if ctx["spread"] <= config.GOOD_SPREAD_PIPS else 0
    score += spread_pts
    parts.append(("Spread", spread_pts))

    # 9) Risk / Reward (+1) and plan
    plan, block = build_plan(d, ctx)
    rr_pts = 0
    if plan and plan["rr"] >= 2.0:
        rr_pts = 1
    score += rr_pts
    parts.append(("Risk/Reward", rr_pts))

    entry_type = "Market"
    if sweep:
        entry_type = "Liquidity Reclaim"
    elif zone:
        entry_type = "%s Pullback" % zone["kind"]
    elif event_dir(s15["event"]) == d:
        entry_type = "Breakout / Continuation"

    return {
        "dir": d, "score": score, "parts": parts, "reasons": reasons,
        "setup": " + ".join(setup) if setup else "Trend Continuation",
        "plan": plan, "block": block, "entry_type": entry_type,
        "has_sweep": bool(sweep), "htf_pts": htf,
    }


def quality(score):
    if score >= 11:
        return "very strong setup"
    if score >= 9:
        return "strong setup"
    if score >= 7:
        return "good setup"
    if score >= 5:
        return "weak setup"
    return "no setup"


# ------------------------------------------------------------------
# Public entry point
# ------------------------------------------------------------------
def _market_lines(ctx):
    s15 = ctx["s15"]["trend"]
    lbl15 = {"bull": "bullish structure", "bear": "bearish structure"}.get(s15, "range")
    if ctx["sweep"][1]:
        l5 = "bullish liquidity sweep detected"
    elif ctx["sweep"][-1]:
        l5 = "bearish liquidity sweep detected"
    else:
        l5 = "waiting for liquidity sweep"
    return ["1H %s" % h1_bias(ctx), "15M %s" % lbl15, "5M %s" % l5]


def wait_result(reasons, market, price=None, spread=None, score=0):
    return {
        "signal": "WAIT", "reasons": reasons or ["No high-quality setup yet."], "market": market,
        "price": price, "spread_pips": spread, "score": score, "confidence": 0,
        "time": time.time(),
    }


def analyze(snap, bid, ask):
    spread = (ask - bid) / PIP
    price = (bid + ask) / 2.0

    ctx, err = build_context(snap, bid, ask)
    if ctx is None:
        return wait_result([err], [], price, spread)

    market = _market_lines(ctx)

    if spread > config.MAX_SPREAD_PIPS:
        return wait_result(["Spread too high (%.1f pips)" % spread], market, price, spread)

    evs = {1: evaluate(1, ctx), -1: evaluate(-1, ctx)}

    def needed(ev):
        n = config.MIN_SIGNAL_SCORE
        if ev["htf_pts"] == 0:
            n += config.COUNTER_TREND_EXTRA_SCORE
        return n

    valid = [
        ev for ev in evs.values()
        if ev["plan"] and ev["score"] >= needed(ev) and (ev["has_sweep"] or ev["parts"][6][1] or ev["parts"][2][1] and ev["parts"][1][1])
    ]
    # the gate above needs: a sweep, OR a displacement, OR (liquidity + structure) - keeps it non-strict

    if valid:
        best = max(valid, key=lambda e: (e["score"], e["htf_pts"]))
        p = best["plan"]
        return {
            "signal": "BUY" if best["dir"] == 1 else "SELL",
            "price": price, "bid": bid, "ask": ask, "spread_pips": spread,
            "entry": p["entry"], "sl": p["sl"], "tp1": p["tp1"], "tp2": p["tp2"], "tp3": p["tp3"],
            "rr": p["rr"], "risk_pips": p["risk_pips"],
            "score": best["score"], "confidence": min(10, best["score"]),
            "quality": quality(best["score"]), "setup": best["setup"], "entry_type": best["entry_type"],
            "reasons": best["reasons"], "market": market, "parts": best["parts"],
            "time": time.time(),
        }

    # WAIT with clear reasons
    reasons = []
    if not evs[1]["has_sweep"] and not evs[-1]["has_sweep"]:
        reasons.append("No clean liquidity sweep")
    if ctx["s15"]["trend"] == "range":
        reasons.append("Market structure unclear (15M range)")
    if 0.4 <= ctx["pd_pos"] <= 0.6:
        reasons.append("Price is in the middle of range")
    for ev in evs.values():
        if ev["block"] and ev["score"] >= config.MIN_SIGNAL_SCORE - 1 and ev["block"] not in reasons:
            reasons.append("%s: %s" % ("BUY" if ev["dir"] == 1 else "SELL", ev["block"]))
    best_ev = max(evs.values(), key=lambda e: e["score"])
    if best_ev["score"] > 0:
        reasons.append(
            "Best score %d/%d (%s) is below the threshold"
            % (best_ev["score"], MAX_SCORE, "BUY" if best_ev["dir"] == 1 else "SELL")
        )
    reasons = reasons[:4] or ["No high-quality setup yet."]
    return wait_result(reasons, market, price, spread, best_ev["score"])
