import os
import time
from datetime import datetime
from collections import deque

from twisted.internet import reactor

from ctrader_open_api import Client
from ctrader_open_api import EndPoints
from ctrader_open_api import TcpProtocol
from ctrader_open_api import Protobuf

from ctrader_open_api.messages.OpenApiCommonMessages_pb2 import (
    ProtoHeartbeatEvent,
    ProtoErrorRes,
)

from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAApplicationAuthReq,
    ProtoOAApplicationAuthRes,
    ProtoOAGetAccountListByAccessTokenReq,
    ProtoOAGetAccountListByAccessTokenRes,
    ProtoOAAccountAuthReq,
    ProtoOAAccountAuthRes,
    ProtoOASymbolsListReq,
    ProtoOASymbolsListRes,
    ProtoOASubscribeSpotsReq,
    ProtoOASpotEvent,
    ProtoOAGetTrendbarsReq,
    ProtoOAGetTrendbarsRes,
)

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN")

HOST = EndPoints.PROTOBUF_DEMO_HOST
PORT = EndPoints.PROTOBUF_PORT

MAX_CANDLES = 100

account_id = None
eurusd_symbol_id = None

pending_history = []

timeframes = {
    "1M": {
        "minutes": 1,
        "period": 1,
        "candles": deque(maxlen=MAX_CANDLES),
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },
    "5M": {
        "minutes": 5,
        "period": 5,
        "candles": deque(maxlen=MAX_CANDLES),
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },
    "15M": {
        "minutes": 15,
        "period": 15,
        "candles": deque(maxlen=MAX_CANDLES),
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },
    "1H": {
        "minutes": 60,
        "period": 60,
        "candles": deque(maxlen=MAX_CANDLES),
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },
}

client = Client(
    HOST,
    PORT,
    TcpProtocol
)


def on_error(failure):
    print("")
    print("==========================================")
    print("CTRADER CONNECTION ERROR")
    print("==========================================")
    print(failure)


def calculate_ema(values, period):
    if len(values) < period:
        return None

    multiplier = 2 / (period + 1)

    ema = sum(
        values[:period]
    ) / period

    for price in values[period:]:
        ema = (
            (price - ema) *
            multiplier
        ) + ema

    return ema


def calculate_atr(candles, period=14):
    if len(candles) < period + 1:
        return None

    true_ranges = []

    for i in range(1, len(candles)):
        current = candles[i]
        previous = candles[i - 1]

        high = current["high"]
        low = current["low"]
        previous_close = previous["close"]

        tr1 = high - low
        tr2 = abs(
            high - previous_close
        )
        tr3 = abs(
            low - previous_close
        )

        true_ranges.append(
            max(
                tr1,
                tr2,
                tr3
            )
        )

    if len(true_ranges) < period:
        return None

    return (
        sum(
            true_ranges[-period:]
        ) / period
    )


def print_market_data(name):
    data = timeframes[name]

    candles = list(
        data["candles"]
    )

    closes = [
        candle["close"]
        for candle in candles
    ]

    ema20 = calculate_ema(
        closes,
        20
    )

    ema50 = calculate_ema(
        closes,
        50
    )

    atr14 = calculate_atr(
        candles,
        14
    )

    print("")
    print("##########################################")
    print(name, "MARKET DATA")
    print("##########################################")

    print(
        "Candles:",
        len(candles)
    )

    if candles:
        print(
            "Latest Close:",
            candles[-1]["close"]
        )

    print(
        "EMA20:",
        ema20
    )

    print(
        "EMA50:",
        ema50
    )

    print(
        "ATR14:",
        atr14
    )

    print("##########################################")


def save_candle(name):
    data = timeframes[name]

    if data["current"] is None:
        return

    if data["open"] is None:
        return

    candle = {
        "time": data["current"],
        "open": data["open"],
        "high": data["high"],
        "low": data["low"],
        "close": data["close"],
    }

    data["candles"].append(
        candle
    )

    print("")
    print("==========================================")
    print(name, "CANDLE SAVED")
    print("==========================================")

    print(
        "Time:",
        candle["time"]
    )

    print(
        "Open:",
        candle["open"]
    )

    print(
        "High:",
        candle["high"]
    )

    print(
        "Low:",
        candle["low"]
    )

    print(
        "Close:",
        candle["close"]
    )

    print(
        "Stored candles:",
        len(data["candles"])
    )


def update_timeframe(name, price, dt):
    data = timeframes[name]

    minutes = data["minutes"]

    total_minutes = (
        dt.hour * 60 +
        dt.minute
    )

    bucket = (
        total_minutes // minutes
    ) * minutes

    period_time = (
        f"{dt.year:04d}-"
        f"{dt.month:02d}-"
        f"{dt.day:02d} "
        f"{bucket // 60:02d}:"
        f"{bucket % 60:02d}"
    )

    if data["current"] is None:
        data["current"] = period_time

        data["open"] = price
        data["high"] = price
        data["low"] = price
        data["close"] = price

        print("")
        print("------------------------------------------")
        print(
            name,
            "CANDLE STARTED"
        )
        print(
            "Time:",
            period_time
        )
        print(
            "Open:",
            price
        )
        print("------------------------------------------")

        return

    if period_time == data["current"]:

        if price > data["high"]:
            data["high"] = price

        if price < data["low"]:
            data["low"] = price

        data["close"] = price

        return

    save_candle(name)

    data["current"] = period_time

    data["open"] = price
    data["high"] = price
    data["low"] = price
    data["close"] = price

    print("")
    print("------------------------------------------")
    print(
        name,
        "NEW CANDLE"
    )
    print(
        "Time:",
        period_time
    )
    print(
        "Open:",
        price
    )
    print("------------------------------------------")

    print_market_data(name)


def process_price(price, timestamp):
    try:
        if timestamp:
            dt = datetime.fromtimestamp(
                timestamp / 1000
            )
        else:
            dt = datetime.now()

        print("")
        print(
            "PRICE TIME:",
            dt.strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        )

        update_timeframe(
            "1M",
            price,
            dt
        )

        update_timeframe(
            "5M",
            price,
            dt
        )

        update_timeframe(
            "15M",
            price,
            dt
        )

        update_timeframe(
            "1H",
            price,
            dt
        )

    except Exception as e:
        print("")
        print("==========================================")
        print("TIMEFRAME ERROR")
        print("==========================================")
        print(
            repr(e)
        )


def connected(client):
    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER DEMO")
    print("==========================================")

    request = ProtoOAApplicationAuthReq()

    request.clientId = CLIENT_ID
    request.clientSecret = CLIENT_SECRET

    print(
        "Authorizing application..."
    )

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def get_accounts():
    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    print("")
    print(
        "Requesting authorized accounts..."
    )

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def authorize_account():
    request = ProtoOAAccountAuthReq()

    request.ctidTraderAccountId = int(
        account_id
    )

    request.accessToken = ACCESS_TOKEN

    print("")
    print(
        "Authorizing trading account..."
    )

    print(
        "Account ID:",
        account_id
    )

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def request_symbols():
    request = ProtoOASymbolsListReq()

    request.ctidTraderAccountId = int(
        account_id
    )

    print("")
    print(
        "Requesting symbols..."
    )

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def request_historical_candles():
    global pending_history

    pending_history = [
        "1M",
        "5M",
        "15M",
        "1H",
    ]

    print("")
    print("==========================================")
    print("REQUESTING HISTORICAL CANDLES")
    print("==========================================")

    request_next_history()


def request_next_history():
    global pending_history

    if len(pending_history) == 0:
        print("")
        print("==========================================")
        print("HISTORICAL REQUESTS COMPLETE")
        print("==========================================")

        subscribe_eurusd()

        return

    name = pending_history.pop(0)

    data = timeframes[name]

    request = ProtoOAGetTrendbarsReq()

    request.ctidTraderAccountId = int(
        account_id
    )

    request.symbolId = int(
        eurusd_symbol_id
    )

    request.period = data["period"]

    request.toTimestamp = int(
        time.time() * 1000
    )

    request.count = 100

    print("")
    print(
        "Requesting:",
        name,
        "100 candles"
    )

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def decode_trendbar(bar):
    try:
        low = (
            float(bar.low)
            / 100000
        )

        open_price = (
            low +
            (
                float(bar.deltaOpen)
                / 100000
            )
        )

        close_price = (
            low +
            (
                float(bar.deltaClose)
                / 100000
            )
        )

        high_price = (
            low +
            (
                float(bar.deltaHigh)
                / 100000
            )
        )

        timestamp = (
            float(
                bar.utcTimestampInMinutes
            ) * 60
        )

        dt = datetime.fromtimestamp(
            timestamp
        )

        return {
            "time": dt.strftime(
                "%Y-%m-%d %H:%M"
            ),
            "open": open_price,
            "high": high_price,
            "low": low,
            "close": close_price,
        }

    except Exception as e:
        print("")
        print(
            "TREND BAR DECODE ERROR"
        )
        print(
            repr(e)
        )

        return None


def store_historical_candles(
    name,
    trendbars
):
    data = timeframes[name]

    candles = []

    for bar in trendbars:
        candle = decode_trendbar(
            bar
        )

        if candle is not None:
            candles.append(
                candle
            )

    candles.sort(
        key=lambda x: x["time"]
    )

    data["candles"].clear()

    for candle in candles[-MAX_CANDLES:]:
        data["candles"].append(
            candle
        )

    print("")
    print("==========================================")
    print(
        name,
        "HISTORICAL DATA READY"
    )
    print("==========================================")

    print(
        "Stored:",
        len(data["candles"])
    )

    if len(data["candles"]) > 0:
        print(
            "First:",
            data["candles"][0]["time"]
        )

        print(
            "Last:",
            data["candles"][-1]["time"]
        )

    print_market_data(
        name
    )
    def subscribe_eurusd():
    request = ProtoOASubscribeSpotsReq()

    request.ctidTraderAccountId = int(
        account_id
    )

    request.symbolId.append(
        int(eurusd_symbol_id)
    )

    print("")
    print("==========================================")
    print("SUBSCRIBING TO EUR/USD LIVE PRICES")
    print("==========================================")

    deferred = client.send(
        request
    )

    deferred.addErrback(
        on_error
    )


def on_message(client, message):
    global account_id
    global eurusd_symbol_id

    try:
        payload_type = message.payloadType

        if (
            payload_type ==
            ProtoOAApplicationAuthRes().payloadType
        ):
            print("")
            print(
                "APPLICATION AUTHORIZED"
            )

            get_accounts()

        elif (
            payload_type ==
            ProtoOAGetAccountListByAccessTokenRes().payloadType
        ):
            payload = Protobuf.extract(
                message
            )

            print("")
            print(
                "AUTHORIZED ACCOUNTS"
            )

            if len(
                payload.ctidTraderAccount
            ) == 0:
                print(
                    "NO ACCOUNTS FOUND"
                )
                return

            for account in (
                payload.ctidTraderAccount
            ):
                print(
                    "Account ID:",
                    account.ctidTraderAccountId
                )

            account_id = (
                payload.ctidTraderAccount[0]
                .ctidTraderAccountId
            )

            authorize_account()

        elif (
            payload_type ==
            ProtoOAAccountAuthRes().payloadType
        ):
            print("")
            print("==========================================")
            print(
                "ACCOUNT AUTHORIZED"
            )
            print(
                "Account ID:",
                account_id
            )
            print("==========================================")

            print(
                "CTRADER CONNECTION SUCCESS"
            )

            print(
                "DEMO ACCOUNT READY"
            )

            request_symbols()

        elif (
            payload_type ==
            ProtoOASymbolsListRes().payloadType
        ):
            payload = Protobuf.extract(
                message
            )

            print("")
            print(
                "SYMBOL LIST RECEIVED"
            )

            eurusd_symbol_id = None

            for symbol in payload.symbol:
                symbol_name = (
                    symbol.symbolName
                )

                normalized = (
                    symbol_name.upper()
                    .replace("/", "")
                    .replace("_", "")
                    .replace("-", "")
                    .replace(" ", "")
                )

                if normalized.startswith(
                    "EURUSD"
                ):
                    eurusd_symbol_id = (
                        symbol.symbolId
                    )

                    print(
                        "EUR/USD FOUND"
                    )

                    print(
                        "Symbol:",
                        symbol_name
                    )

                    print(
                        "Symbol ID:",
                        eurusd_symbol_id
                    )

                    break

            if (
                eurusd_symbol_id
                is None
            ):
                print(
                    "EUR/USD NOT FOUND"
                )
                return

            request_historical_candles()

        elif (
            payload_type ==
            ProtoOAGetTrendbarsRes().payloadType
        ):
            payload = Protobuf.extract(
                message
            )

            if len(
                pending_history
            ) == 3:
                name = "1M"

            elif len(
                pending_history
            ) == 2:
                name = "5M"

            elif len(
                pending_history
            ) == 1:
                name = "15M"

            else:
                name = "1H"

            print("")
            print("==========================================")
            print(
                "HISTORICAL CANDLES RECEIVED"
            )
            print("==========================================")

            print(
                "Timeframe:",
                name
            )

            print(
                "Candles received:",
                len(
                    payload.trendbar
                )
            )

            store_historical_candles(
                name,
                payload.trendbar
            )

            request_next_history()

        elif (
            payload_type ==
            ProtoOASpotEvent().payloadType
        ):
            payload = Protobuf.extract(
                message
            )

            bid = None
            ask = None

            if payload.HasField(
                "bid"
            ):
                bid = (
                    payload.bid /
                    100000
                )

            if payload.HasField(
                "ask"
            ):
                ask = (
                    payload.ask /
                    100000
                )

            if payload.HasField(
                "timestamp"
            ):
                timestamp = (
                    payload.timestamp
                )
            else:
                timestamp = int(
                    time.time() *
                    1000
                )

            if (
                bid is not None
                and ask is not None
            ):
                price = (
                    bid + ask
                ) / 2

            elif bid is not None:
                price = bid

            elif ask is not None:
                price = ask

            else:
                return

            if (
                bid is not None
                and ask is not None
            ):
                spread = (
                    ask - bid
                )
            else:
                spread = None

            print("")
            print("==========================================")
            print(
                "SPOT EVENT RECEIVED"
            )
            print("==========================================")

            print(
                "LIVE PRICE:",
                price
            )

            print(
                "Bid:",
                bid
            )

            print(
                "Ask:",
                ask
            )

            print(
                "Spread:",
                spread
            )

            process_price(
                price,
                timestamp
            )

        elif (
            payload_type ==
            ProtoHeartbeatEvent().payloadType
        ):
            pass

        elif (
            payload_type ==
            ProtoErrorRes().payloadType
        ):
            payload = Protobuf.extract(
                message
            )

            print("")
            print(
                "CTRADER ERROR"
            )

            print(
                payload
            )

    except Exception as e:
        print("")
        print("==========================================")
        print(
            "MESSAGE HANDLER ERROR"
        )
        print("==========================================")
        print(
            repr(e)
        )


def disconnected(client, reason):
    print("")
    print("==========================================")
    print(
        "DISCONNECTED FROM CTRADER"
    )
    print(
        "Reason:",
        reason
    )
    print("==========================================")


client.setConnectedCallback(
    connected
)

client.setDisconnectedCallback(
    disconnected
)

client.setMessageReceivedCallback(
    on_message
)

print("")
print("==========================================")
print("AYMAN TRADER")
print("==========================================")

print(
    "Starting cTrader DEMO connection..."
)

client.startService()

reactor.run()
