import os

# ------------------------------------------------------------------
# Symbol / prices
# ------------------------------------------------------------------
SYMBOL_NAME = "BITCOIN"          # name of the symbol on your cTrader broker
SYMBOL_LABEL = "BTC/USD"        # shown in Telegram messages
SYMBOL_ID_FALLBACK = None       # set a number only if the name lookup fails and you know the ID
PRICE_SCALE = 100000.0          # cTrader sends prices as integers (price * 100000)
PIP = 1.0                       # 1 "pip" = 1 USD for BTC/USD (used for spread / distances in logs)
UNIT = "USD"                    # unit name printed next to spreads and distances
POINT = 0.01                    # 1 point = 0.01 USD (as in the strategy spec)
DIGITS = 2
MARKET_24_7 = True              # crypto trades all week; set False for forex
MAX_VALID_SPREAD = 500.0        # prices with a bigger spread are ignored as invalid (price units)
BT_DEFAULT_SPREAD = 15.0        # backtest assumption: spread in USD
BT_DEFAULT_SLIP = 2.0           # backtest assumption: slippage in USD

# ------------------------------------------------------------------
# Timeframes
# ------------------------------------------------------------------
TIMEFRAMES = ["1M", "5M", "15M", "1H"]
TF_SECONDS = {"1M": 60, "5M": 300, "15M": 900, "1H": 3600}
# ProtoOATrendbarPeriod enum values
TF_PERIOD = {"1M": 1, "5M": 5, "15M": 7, "1H": 9}

HISTORY_MIN_CANDLES = 100
KEEP_CANDLES = 600
HISTORY_COUNT_REQUEST = 3000
# lookback windows (hours) tried in order until >= HISTORY_MIN_CANDLES are returned
HISTORY_LOOKBACK_HOURS = {
    "1M": [8, 20, 40],
    "5M": [12, 48, 120],
    "15M": [36, 120, 360],
    "1H": [150, 400, 900],
}

# ------------------------------------------------------------------
# Connection / timeouts
# ------------------------------------------------------------------
REQUEST_TIMEOUT_SECONDS = 20
SETUP_TIMEOUT_SECONDS = 150          # whole connect + auth + history + subscribe
HEARTBEAT_SECONDS = 10
STALL_RECONNECT_SECONDS = 300        # no price for this long (market open) -> reconnect
MIN_SECONDS_BETWEEN_RECONNECTS = 30
RECONNECT_DELAY_SECONDS = 3

# ------------------------------------------------------------------
# Runtime / loop
# ------------------------------------------------------------------
ANALYSIS_INTERVAL_SECONDS = 300      # analysis every 5 minutes (aligned to 5M candle close)
ANALYSIS_DELAY_AFTER_CLOSE = 3       # seconds after the candle closes
STALE_PRICE_SECONDS = 120
STATUS_LOG_SECONDS = 60
# GitHub Actions job limit is 6 hours; stop a little earlier, the schedule starts a new run
MAX_RUNTIME_SECONDS = 340 * 60

# ------------------------------------------------------------------
# Strategy
# ------------------------------------------------------------------
MAX_SPREAD_PIPS = 50.0               # USD
GOOD_SPREAD_PIPS = 15.0
MIN_SIGNAL_SCORE = 6                 # 5-6 weak, 7-8 good, 9-10 strong, 11+ very strong
COUNTER_TREND_EXTRA_SCORE = 2        # extra points needed when against the 1H bias
MIN_SL_PIPS = 4.0                    # (not used by the ARIMA-GARCH strategy)
MAX_SL_PIPS = 15.0
MIN_FIRST_TARGET_R = 0.8             # nearest liquidity must be at least this many R away
EQUAL_LEVEL_TOL_PIPS = 0.8

# ------------------------------------------------------------------
# Telegram / signal tracking
# ------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
SIGNAL_TTL_MINUTES = 90
UPDATE_SL_PIPS = 200.0               # USD: re-send an active signal only if SL moved this much
UPDATE_TP_PIPS = 200.0
UPDATE_ENTRY_PIPS = 300.0
