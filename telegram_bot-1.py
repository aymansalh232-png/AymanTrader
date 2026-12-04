import time

import requests
from twisted.internet.threads import deferToThread

import config

PIP = config.PIP


def log(message=""):
    print(message, flush=True)


def _clean(text):
    """Remove the bot token from any text before logging it."""
    token = config.TELEGRAM_BOT_TOKEN
    if token:
        text = text.replace(token, "***")
    return text


def fmt(price):
    return ("%." + str(config.DIGITS) + "f") % price


# ------------------------------------------------------------------
# Sending
# ------------------------------------------------------------------
def send_telegram(text):
    """Blocking send (runs in a thread). Never raises."""
    log("---------- TELEGRAM MESSAGE ----------")
    log(text)
    log("--------------------------------------")

    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        log("TELEGRAM NOT CONFIGURED (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID missing) - printed in logs only")
        return False

    url = "https://api.telegram.org/bot%s/sendMessage" % config.TELEGRAM_BOT_TOKEN
    payload = {"chat_id": config.TELEGRAM_CHAT_ID, "text": text, "disable_web_page_preview": True}

    for attempt in (1, 2, 3):
        try:
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                log("TELEGRAM SENT")
                return True
            log("TELEGRAM ERROR: HTTP %s %s" % (r.status_code, _clean(r.text[:200])))
            if r.status_code in (400, 401, 403, 404):
                return False  # configuration problem, retrying will not help
        except Exception as e:
            log("TELEGRAM FAILURE (attempt %d): %s: %s" % (attempt, type(e).__name__, _clean(str(e))[:200]))
        time.sleep(2)
    return False


def send_async(text):
    d = deferToThread(send_telegram, text)
    d.addErrback(lambda f: log("TELEGRAM THREAD ERROR: %s" % _clean(f.getErrorMessage())))
    return d


# ------------------------------------------------------------------
# Message formatting
# ------------------------------------------------------------------
def format_signal(r, tag=None):
    icon = "🟢" if r["signal"] == "BUY" else "🔴"
    lines = ["%s %s — %s" % (icon, config.SYMBOL_LABEL, r["signal"])]
    if tag:
        lines.append("(%s)" % tag)
    lines += [
        "",
        "Entry: %s" % fmt(r["entry"]),
        "SL: %s" % fmt(r["sl"]),
        "",
        "TP1: %s" % fmt(r["tp1"]),
        "TP2: %s" % fmt(r["tp2"]),
        "TP3: %s" % fmt(r["tp3"]),
        "",
        "RR: 1:%s" % (("%.1f" if r["rr"] >= 0.1 else "%.4f") % r["rr"]),
        "",
        "Confidence: %d/10 (%s)" % (r["confidence"], r.get("quality", "")),
        "",
        "Setup:",
        "%s" % r["setup"],
        "Entry type: %s" % r.get("entry_type", "Market"),
        "",
        "Reason:",
    ]
    lines += r["reasons"]
    lines += ["", "Spread: %.2f %s" % (r["spread_pips"], config.UNIT)]
    return "\n".join(lines)


def format_wait(r):
    lines = ["⚪ %s — WAIT" % config.SYMBOL_LABEL, "", "Reason:"]
    lines += r["reasons"]
    if r.get("market"):
        lines += ["", "Market:"] + r["market"]
    return "\n".join(lines)


# ------------------------------------------------------------------
# Signal tracking: send only when something changes
# ------------------------------------------------------------------
class Notifier:
    def __init__(self, sender=send_async):
        self.send = sender
        self.active = None
        self.first_wait_sent = False

    # --- called on every analysis ---
    def handle(self, result, now=None):
        now = time.time() if now is None else now
        sig = result["signal"]

        if sig in ("BUY", "SELL"):
            if self.active is None:
                self._activate(result, now, None)
            elif self.active["signal"] != sig:
                self._activate(result, now, "SIGNAL CHANGED")
            else:
                reason = self._changed(result)
                if reason:
                    self._activate(result, now, "UPDATED: %s" % reason)
            return

        # WAIT
        if self.active:
            if now - self.active["time"] > config.SIGNAL_TTL_MINUTES * 60:
                a = self.active
                self.active = None
                self.first_wait_sent = True
                self.send("⌛ %s — %s signal expired\nNo TP/SL reached in %d minutes."
                          % (config.SYMBOL_LABEL, a["signal"], config.SIGNAL_TTL_MINUTES))
            return

        if not self.first_wait_sent:
            self.first_wait_sent = True
            self.send(format_wait(result))

    def _changed(self, r):
        a = self.active
        if abs(r["sl"] - a["sl"]) >= config.UPDATE_SL_PIPS * PIP:
            return "SL changed"
        if abs(r["tp2"] - a["tp2"]) >= config.UPDATE_TP_PIPS * PIP:
            return "TP changed"
        if abs(r["entry"] - a["entry"]) >= config.UPDATE_ENTRY_PIPS * PIP:
            return "Entry changed"
        return None

    def _activate(self, r, now, tag):
        self.active = {
            "signal": r["signal"], "entry": r["entry"], "sl": r["sl"],
            "tp1": r["tp1"], "tp2": r["tp2"], "tp3": r["tp3"],
            "time": now, "hit": set(),
        }
        self.first_wait_sent = True
        self.send(format_signal(r, tag))

    # --- called on every tick: SL / TP tracking ---
    def check_price(self, bid, ask, now=None):
        a = self.active
        if not a:
            return
        buy = a["signal"] == "BUY"
        px = bid if buy else ask  # the price at which the position would close

        sl_hit = px <= a["sl"] if buy else px >= a["sl"]
        if sl_hit:
            self.active = None
            self.first_wait_sent = True
            self.send("❌ %s — %s invalidated\nStop Loss hit: %s" % (config.SYMBOL_LABEL, a["signal"], fmt(a["sl"])))
            return

        for name in ("tp1", "tp2", "tp3"):
            if name in a["hit"]:
                continue
            hit = px >= a[name] if buy else px <= a[name]
            if hit:
                a["hit"].add(name)
                self.send("🎯 %s — %s %s reached: %s" % (config.SYMBOL_LABEL, a["signal"], name.upper(), fmt(a[name])))
        if "tp3" in a["hit"]:
            self.active = None
            self.first_wait_sent = True
