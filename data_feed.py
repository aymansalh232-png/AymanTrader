import os
import time

from twisted.internet import defer, reactor
from twisted.internet.task import LoopingCall

from ctrader_open_api import Client, EndPoints, Protobuf, TcpProtocol
from ctrader_open_api.messages.OpenApiCommonMessages_pb2 import ProtoHeartbeatEvent
from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAAccountAuthReq,
    ProtoOAApplicationAuthReq,
    ProtoOAGetAccountListByAccessTokenReq,
    ProtoOAGetTrendbarsReq,
    ProtoOASubscribeSpotsReq,
    ProtoOASymbolsListReq,
)

import config
from market_engine import is_market_closed

FATAL_WORDS = ("AUTH", "TOKEN", "CREDENTIAL", "UNAUTHORIZED")


def log(message=""):
    print(message, flush=True)


class CTraderFeed:
    """Connects to cTrader Open API (Demo), authorizes, loads history, streams the configured symbol (config.SYMBOL_NAME)."""

    def __init__(self, engine, on_ready, on_tick, on_fatal):
        self.engine = engine
        self.on_ready = on_ready
        self.on_tick = on_tick
        self.on_fatal = on_fatal

        self.client_id = os.environ.get("CTRADER_CLIENT_ID", "").strip()
        self.client_secret = os.environ.get("CTRADER_CLIENT_SECRET", "").strip()
        self.access_token = os.environ.get("CTRADER_ACCESS_TOKEN", "").strip()

        self.client = None
        self.gen = 0
        self.account_id = None
        self.symbol_id = None

        self.setup_done = False
        self.setup_started = time.time()
        self.wait_first_tick = False
        self.sub_time = 0.0
        self.last_tick = 0.0
        self.last_reconnect = 0.0
        self.last_warn = 0.0
        self.last_invalid_log = 0.0
        self.bid = None
        self.ask = None
        self.stopped = False
        self.loops = []

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self):
        log("CHECKING SECRETS (values are never printed)...")
        log("CTRADER_CLIENT_ID: %s" % ("SET" if self.client_id else "MISSING"))
        log("CTRADER_CLIENT_SECRET: %s" % ("SET" if self.client_secret else "MISSING"))
        log("CTRADER_ACCESS_TOKEN: %s" % ("SET" if self.access_token else "MISSING"))
        log("")
        if not (self.client_id and self.client_secret and self.access_token):
            self.on_fatal("cTrader secrets are missing in GitHub Secrets")
            return

        for fn, secs in ((self._heartbeat, config.HEARTBEAT_SECONDS), (self._watchdog, 15)):
            lc = LoopingCall(fn)
            lc.start(secs, now=False)
            self.loops.append(lc)
        self._connect()

    def stop(self):
        self.stopped = True
        for lc in self.loops:
            try:
                if lc.running:
                    lc.stop()
            except Exception:
                pass
        self._stop_client()

    def _stop_client(self):
        old = self.client
        self.client = None
        if old is not None:
            try:
                d = old.stopService()
                if isinstance(d, defer.Deferred):
                    d.addErrback(lambda f: None)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------
    def _connect(self):
        if self.stopped:
            return
        self.gen += 1
        gen = self.gen
        self.setup_done = False
        self.wait_first_tick = False
        self.bid = self.ask = None
        self._stop_client()

        client = Client(EndPoints.PROTOBUF_DEMO_HOST, EndPoints.PROTOBUF_PORT, TcpProtocol)
        client.setConnectedCallback(lambda c: self._on_connected(gen))
        client.setDisconnectedCallback(lambda c, reason: self._on_disconnected(gen, reason))
        client.setMessageReceivedCallback(lambda c, m: self._on_message(gen, m))
        self.client = client
        self.setup_started = time.time()

        log("CONNECTING TO CTRADER DEMO (%s:%s)..." % (EndPoints.PROTOBUF_DEMO_HOST, EndPoints.PROTOBUF_PORT))
        try:
            client.startService()
        except Exception as e:
            log("ERROR: startService failed: %s: %s" % (type(e).__name__, e))
            self._force_reconnect("startService failed")

    def _force_reconnect(self, reason):
        if self.stopped:
            return
        now = time.time()
        if now - self.last_reconnect < config.MIN_SECONDS_BETWEEN_RECONNECTS:
            return
        self.last_reconnect = now
        self.setup_done = False
        self.gen += 1  # invalidate callbacks of the old connection
        log("RECONNECTING (%s) in %ds..." % (reason, config.RECONNECT_DELAY_SECONDS))
        reactor.callLater(config.RECONNECT_DELAY_SECONDS, self._connect)

    def _on_connected(self, gen):
        if gen != self.gen:
            return
        self.setup_done = False
        self.setup_started = time.time()
        log("CONNECTED")
        log("")
        log("AUTHORIZING APPLICATION...")
        req = ProtoOAApplicationAuthReq()
        req.clientId = self.client_id
        req.clientSecret = self.client_secret
        self._send(gen, req, "application auth", self._on_app_auth_ok)

    def _on_disconnected(self, gen, reason):
        if gen != self.gen:
            return
        log("DISCONNECTED: %s" % (reason,))
        self.setup_done = False
        self.setup_started = time.time()  # give the library time to reconnect by itself

    # ------------------------------------------------------------------
    # Generic request helper
    # ------------------------------------------------------------------
    def _send(self, gen, request, what, on_ok, on_error=None):
        def handle_response(response):
            if gen != self.gen:
                return
            try:
                message = Protobuf.extract(response)
                name = type(message).__name__
            except Exception as e:
                log("ERROR: cannot read response for %s: %s: %s" % (what, type(e).__name__, e))
                self._force_reconnect("bad response")
                return

            if "Error" in name:
                code = getattr(message, "errorCode", "?")
                desc = getattr(message, "description", "")
                log("ERROR: %s during %s: errorCode=%s description=%s" % (name, what, code, desc))
                if on_error:
                    on_error(code, desc)
                elif any(w in str(code).upper() for w in FATAL_WORDS):
                    log("INVALID CREDENTIALS / TOKEN")
                    self.on_fatal("%s: %s" % (what, code))
                else:
                    self._force_reconnect("%s failed" % what)
                return

            try:
                on_ok(message)
            except Exception as e:
                log("ERROR: processing %s: %s: %s" % (what, type(e).__name__, e))
                self._force_reconnect("processing error")

        def handle_failure(failure):
            if gen != self.gen:
                return
            if failure.check(defer.TimeoutError):
                log("CONNECTION TIMEOUT (%s)" % what)
            else:
                log("ERROR: %s request failed: %s" % (what, failure.getErrorMessage()))
            if on_error:
                on_error("TIMEOUT", what)
            else:
                self._force_reconnect("%s failed" % what)

        try:
            d = self.client.send(request)
            d.addTimeout(config.REQUEST_TIMEOUT_SECONDS, reactor)
            d.addCallbacks(handle_response, handle_failure)
        except Exception as e:
            log("ERROR: could not send %s: %s: %s" % (what, type(e).__name__, e))
            self._force_reconnect("send failed")

    # ------------------------------------------------------------------
    # Setup chain: app auth -> accounts -> account auth -> symbol -> history -> subscribe
    # ------------------------------------------------------------------
    def _on_app_auth_ok(self, message):
        gen = self.gen
        log("APPLICATION AUTHORIZED")
        log("")
        req = ProtoOAGetAccountListByAccessTokenReq()
        req.accessToken = self.access_token
        self._send(gen, req, "account list", self._on_account_list)

    def _on_account_list(self, message):
        gen = self.gen
        accounts = list(message.ctidTraderAccount)
        log("ACCOUNTS FOUND: %d" % len(accounts))
        demo = [a for a in accounts if not a.isLive]
        if not demo:
            self.on_fatal("no DEMO account found for this access token")
            return
        self.account_id = demo[0].ctidTraderAccountId
        log("AUTHORIZING ACCOUNT...")
        req = ProtoOAAccountAuthReq()
        req.ctidTraderAccountId = self.account_id
        req.accessToken = self.access_token
        self._send(gen, req, "account auth", self._on_account_auth_ok)

    def _on_account_auth_ok(self, message):
        gen = self.gen
        log("ACCOUNT AUTHORIZED")
        log("DEMO ACCOUNT READY")
        log("")
        log("LOOKING UP SYMBOL %s..." % config.SYMBOL_NAME)
        req = ProtoOASymbolsListReq()
        req.ctidTraderAccountId = self.account_id
        self._send(gen, req, "symbols list", self._on_symbols, on_error=lambda c, d: self._use_fallback_symbol())

    def _use_fallback_symbol(self):
        if config.SYMBOL_ID_FALLBACK is None:
            self.on_fatal("symbol %s not found and no SYMBOL_ID_FALLBACK is set in config.py" % config.SYMBOL_NAME)
            return
        self.symbol_id = config.SYMBOL_ID_FALLBACK
        log("WARNING: symbol lookup failed, using fallback Symbol ID %s" % self.symbol_id)
        self._start_history()

    def _on_symbols(self, message):
        wanted = config.SYMBOL_NAME.upper().replace("/", "")
        found, candidates = None, []
        for s in message.symbol:
            norm = s.symbolName.upper().replace("/", "")
            if norm == wanted:
                found = s.symbolId
                log("SYMBOL FOUND: %s (Symbol ID: %s)" % (s.symbolName, found))
                break
            if wanted[:3] in norm or "BITCOIN" in norm:
                candidates.append("%s (id %s)" % (s.symbolName, s.symbolId))
        if found is None:
            log("WARNING: %s not found in the broker symbol list" % config.SYMBOL_NAME)
            if candidates:
                log("Similar symbols: %s" % ", ".join(candidates[:15]))
                log("Set SYMBOL_NAME in config.py to the exact name above")
            self._use_fallback_symbol()
            return
        self.symbol_id = found
        self._start_history()

    # ---------------- history ----------------
    def _start_history(self):
        gen = self.gen
        log("")
        log("REQUESTING HISTORICAL DATA...")
        self._history_step(gen, 0)

    def _history_step(self, gen, idx):
        if gen != self.gen:
            return
        if idx >= len(config.TIMEFRAMES):
            self._subscribe(gen)
            return
        tf = config.TIMEFRAMES[idx]
        self._fetch_tf(gen, tf, 0, lambda: self._history_step(gen, idx + 1))

    def _fetch_tf(self, gen, tf, attempt, done):
        if gen != self.gen:
            return
        hours_list = config.HISTORY_LOOKBACK_HOURS[tf]
        hours = hours_list[min(attempt, len(hours_list) - 1)]
        last_attempt = attempt >= len(hours_list) - 1

        to_ms = int(time.time() * 1000)
        from_ms = to_ms - int(hours * 3600 * 1000)
        if from_ms <= 0 or to_ms <= from_ms:
            log("HISTORICAL DATA FAILURE (%s): invalid fromTimestamp/toTimestamp" % tf)
            done()
            return

        req = ProtoOAGetTrendbarsReq()
        req.ctidTraderAccountId = self.account_id
        req.symbolId = self.symbol_id
        req.period = config.TF_PERIOD[tf]
        req.fromTimestamp = from_ms
        req.toTimestamp = to_ms
        try:
            req.count = config.HISTORY_COUNT_REQUEST
        except Exception:
            log("NOTE: 'count' field not supported by this protobuf version, skipped")

        def ok(message):
            bars = self._convert_bars(message)
            n = len(bars)
            if n >= config.HISTORY_MIN_CANDLES or last_attempt:
                if n == 0:
                    log("EMPTY CANDLES (%s)" % tf)
                else:
                    self.engine.set_history(tf, bars)
                    log("%s READY (%d candles)" % (tf, n))
                done()
            else:
                log("%s: only %d candles with %dh lookback, trying a wider window..." % (tf, n, hours))
                self._fetch_tf(gen, tf, attempt + 1, done)

        def err(code, desc):
            log("HISTORICAL DATA FAILURE (%s): %s %s" % (tf, code, desc))
            done()

        self._send(gen, req, "%s history" % tf, ok, on_error=err)

    def _convert_bars(self, message):
        s = config.PRICE_SCALE
        bars = []
        for tb in message.trendbar:
            low = tb.low
            o = low + getattr(tb, "deltaOpen", 0)
            h = low + getattr(tb, "deltaHigh", 0)
            c = low + getattr(tb, "deltaClose", 0)
            bars.append({"t": tb.utcTimestampInMinutes * 60, "o": o / s, "h": h / s, "l": low / s, "c": c / s})
        bars.sort(key=lambda b: b["t"])
        return bars

    # ---------------- subscribe ----------------
    def _subscribe(self, gen):
        log("")
        log("SUBSCRIBING TO %s..." % config.SYMBOL_LABEL)
        req = ProtoOASubscribeSpotsReq()
        req.ctidTraderAccountId = self.account_id
        req.symbolId.append(self.symbol_id)
        self._send(gen, req, "spot subscription", self._on_subscribed)

    def _on_subscribed(self, message):
        log("SUBSCRIBED")
        self.setup_done = True
        self.sub_time = time.time()
        self.wait_first_tick = True

    # ------------------------------------------------------------------
    # Incoming messages
    # ------------------------------------------------------------------
    def _on_message(self, gen, message):
        if gen != self.gen:
            return
        try:
            msg = Protobuf.extract(message)
        except Exception:
            return
        name = type(msg).__name__
        if name == "ProtoOASpotEvent":
            self._on_spot(msg)
        elif name in ("ProtoOAErrorRes", "ProtoErrorRes"):
            log("API ERROR: %s errorCode=%s %s" % (name, getattr(msg, "errorCode", "?"), getattr(msg, "description", "")))
        elif name in ("ProtoOAAccountDisconnectEvent", "ProtoOAClientDisconnectEvent"):
            log("SERVER DISCONNECT EVENT: %s" % name)
            self._force_reconnect(name)
        elif name == "ProtoOAAccountsTokenInvalidatedEvent":
            log("ACCESS TOKEN INVALIDATED")
            self.on_fatal("access token invalidated")

    def _on_spot(self, msg):
        if msg.symbolId != self.symbol_id:
            return
        s = config.PRICE_SCALE
        if msg.HasField("bid"):
            self.bid = msg.bid / s
        if msg.HasField("ask"):
            self.ask = msg.ask / s
        if self.bid is None or self.ask is None:
            return
        if not (self.bid > 0 and self.ask > 0 and self.ask >= self.bid and (self.ask - self.bid) < config.MAX_VALID_SPREAD):
            now = time.time()
            if now - self.last_invalid_log > 60:
                self.last_invalid_log = now
                log("INVALID PRICE ignored: bid=%s ask=%s" % (self.bid, self.ask))
            return

        now = time.time()
        self.last_tick = now
        if self.wait_first_tick:
            self.wait_first_tick = False
            log("LIVE PRICE:")
            log(("Bid: %." + str(config.DIGITS) + "f") % self.bid)
            log(("Ask: %." + str(config.DIGITS) + "f") % self.ask)
            log("Spread: %.2f %s" % ((self.ask - self.bid) / config.PIP, config.UNIT))
            log("")
            self.on_ready()
        self.on_tick(self.bid, self.ask, now)

    # ------------------------------------------------------------------
    # Background loops
    # ------------------------------------------------------------------
    def _heartbeat(self):
        if self.stopped or not self.setup_done or self.client is None:
            return
        try:
            d = self.client.send(ProtoHeartbeatEvent())
            if isinstance(d, defer.Deferred):
                d.addErrback(lambda f: None)
        except Exception:
            pass

    def _watchdog(self):
        if self.stopped or self.client is None:
            return
        now = time.time()
        if not self.setup_done:
            if now - self.setup_started > config.SETUP_TIMEOUT_SECONDS:
                log("SETUP TIMEOUT")
                self._force_reconnect("setup timeout")
            return
        if is_market_closed(now):
            return
        age = now - max(self.last_tick, self.sub_time)
        if age > 60 and now - self.last_warn > 60:
            self.last_warn = now
            log("WARNING: NO PRICE FOR %ds" % age)
        if age > config.STALL_RECONNECT_SECONDS:
            log("FEED STALLED")
            self._force_reconnect("feed stalled")
