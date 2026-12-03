import os
import time
from datetime import datetime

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
)


# =========================================================
# CONFIG
# =========================================================

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN")

HOST = EndPoints.PROTOBUF_DEMO_HOST
PORT = EndPoints.PROTOBUF_PORT


# =========================================================
# GLOBALS
# =========================================================

account_id = None
eurusd_symbol_id = None


# =========================================================
# TIMEFRAME DATA
# =========================================================

timeframes = {
    "1M": {
        "minutes": 1,
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },

    "5M": {
        "minutes": 5,
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },

    "15M": {
        "minutes": 15,
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },

    "1H": {
        "minutes": 60,
        "current": None,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
    },
}


# =========================================================
# CLIENT
# =========================================================

client = Client(
    HOST,
    PORT,
    TcpProtocol
)


# =========================================================
# CREATE / UPDATE CANDLE
# =========================================================

def update_timeframe(name, price, dt):

    data = timeframes[name]

    minutes = data["minutes"]

    # تحويل الوقت إلى بداية الفترة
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

    # -----------------------------------------------------
    # أول شمعة
    # -----------------------------------------------------

    if data["current"] is None:

        data["current"] = period_time

        data["open"] = price
        data["high"] = price
        data["low"] = price
        data["close"] = price

        print("")
        print("------------------------------------------")
        print(name, "CANDLE STARTED")
        print("Time:", period_time)
        print("Open:", price)
        print("------------------------------------------")

        return

    # -----------------------------------------------------
    # نفس الفترة
    # -----------------------------------------------------

    if period_time == data["current"]:

        if price > data["high"]:
            data["high"] = price

        if price < data["low"]:
            data["low"] = price

        data["close"] = price

        return

    # -----------------------------------------------------
    # فترة جديدة
    # -----------------------------------------------------

    print("")
    print("==========================================")
    print(name, "CANDLE CLOSED")
    print("Time:", data["current"])
    print("Open:", data["open"])
    print("High:", data["high"])
    print("Low:", data["low"])
    print("Close:", data["close"])
    print("==========================================")

    # بدء شمعة جديدة

    data["current"] = period_time

    data["open"] = price
    data["high"] = price
    data["low"] = price
    data["close"] = price

    print("")
    print(name, "CANDLE STARTED")
    print("Time:", period_time)
    print("Open:", price)


# =========================================================
# PROCESS PRICE
# =========================================================

def process_price(price, timestamp):

    try:

        if timestamp:

            dt = datetime.fromtimestamp(
                timestamp / 1000
            )

        else:

            dt = datetime.now()

        print("")
        print("PRICE TIME:", dt.strftime(
            "%Y-%m-%d %H:%M:%S"
        ))

        # تحديث جميع الفريمات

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

        print(repr(e))


# =========================================================
# CONNECTED
# =========================================================

def connected(client):

    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER DEMO")
    print("==========================================")

    request = ProtoOAApplicationAuthReq()

    request.clientId = CLIENT_ID
    request.clientSecret = CLIENT_SECRET

    print("Authorizing application...")

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# GET ACCOUNTS
# =========================================================

def get_accounts():

    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    print("")
    print("Requesting authorized accounts...")

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# AUTHORIZE ACCOUNT
# =========================================================

def authorize_account():

    request = ProtoOAAccountAuthReq()

    request.ctidTraderAccountId = int(account_id)

    request.accessToken = ACCESS_TOKEN

    print("")
    print("Authorizing trading account...")
    print("Account ID:", account_id)

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# REQUEST SYMBOLS
# =========================================================

def request_symbols():

    request = ProtoOASymbolsListReq()

    request.ctidTraderAccountId = int(account_id)

    print("")
    print("Requesting symbols...")

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# SUBSCRIBE EUR/USD
# =========================================================

def subscribe_eurusd():

    request = ProtoOASubscribeSpotsReq()

    request.ctidTraderAccountId = int(account_id)

    request.symbolId.append(
        int(eurusd_symbol_id)
    )

    request.subscribeToSpotTimestamp = True

    print("")
    print("==========================================")
    print("SUBSCRIBING TO EUR/USD SPOT")
    print("Symbol ID:", eurusd_symbol_id)
    print("==========================================")

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    global account_id
    global eurusd_symbol_id

    try:

        payload_type = message.payloadType

        # =================================================
        # APPLICATION AUTH
        # =================================================

        if (
            payload_type ==
            ProtoOAApplicationAuthRes().payloadType
        ):

            print("")
            print("==========================================")
            print("APPLICATION AUTHORIZED")
            print("==========================================")

            get_accounts()

        # =================================================
        # ACCOUNT LIST
        # =================================================

        elif (
            payload_type ==
            ProtoOAGetAccountListByAccessTokenRes().payloadType
        ):

            payload = Protobuf.extract(message)

            print("")
            print("==========================================")
            print("AUTHORIZED ACCOUNTS")
            print("==========================================")

            if len(payload.ctidTraderAccount) == 0:

                print("NO ACCOUNTS FOUND")
                return

            for account in payload.ctidTraderAccount:

                print(
                    "Account ID:",
                    account.ctidTraderAccountId
                )

            account_id = (
                payload.ctidTraderAccount[0]
                .ctidTraderAccountId
            )

            authorize_account()

        # =================================================
        # ACCOUNT AUTH
        # =================================================

        elif (
            payload_type ==
            ProtoOAAccountAuthRes().payloadType
        ):

            print("")
            print("==========================================")
            print("ACCOUNT AUTHORIZED")
            print("Account ID:", account_id)
            print("==========================================")

            print("CTRADER CONNECTION SUCCESS")
            print("DEMO ACCOUNT READY")

            request_symbols()

        # =================================================
        # SYMBOL LIST
        # =================================================

        elif (
            payload_type ==
            ProtoOASymbolsListRes().payloadType
        ):

            payload = Protobuf.extract(message)

            print("")
            print("==========================================")
            print("SYMBOL LIST RECEIVED")
            print("==========================================")

            eurusd_symbol_id = None

            for symbol in payload.symbol:

                name = symbol.symbolName

                normalized = (
                    name.upper()
                    .replace("/", "")
                    .replace("_", "")
                    .replace("-", "")
                    .replace(" ", "")
                )

                print(
                    "Symbol:",
                    name,
                    "| ID:",
                    symbol.symbolId
                )

                if normalized.startswith("EURUSD"):

                    eurusd_symbol_id = (
                        symbol.symbolId
                    )

            if eurusd_symbol_id is None:

                print("")
                print("EUR/USD NOT FOUND")

                return

            print("")
            print("==========================================")
            print("EUR/USD FOUND")
            print("Symbol ID:", eurusd_symbol_id)
            print("==========================================")

            subscribe_eurusd()

        # =================================================
        # SPOT EVENT
        # =================================================

        elif (
            payload_type ==
            ProtoOASpotEvent().payloadType
        ):

            payload = Protobuf.extract(message)

            bid = None
            ask = None

            if payload.HasField("bid"):

                bid = payload.bid / 100000

            if payload.HasField("ask"):

                ask = payload.ask / 100000

            if payload.HasField("timestamp"):

                timestamp = payload.timestamp

            else:

                timestamp = int(
                    time.time() * 1000
                )

            # ------------------------------------------------
            # PRICE
            # ------------------------------------------------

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

            # ------------------------------------------------
            # SPREAD
            # ------------------------------------------------

            if (
                bid is not None
                and ask is not None
            ):

                spread = ask - bid

            else:

                spread = None

            print("")
            print("==========================================")
            print("SPOT EVENT RECEIVED")
            print("==========================================")

            print("Raw Bid:", payload.bid if payload.HasField("bid") else None)
            print("Raw Ask:", payload.ask if payload.HasField("ask") else None)
            print("Raw Timestamp:", timestamp)

            print("LIVE PRICE:", price)
            print("Bid:", bid)
            print("Ask:", ask)
            print("Spread:", spread)

            # بناء الفريمات

            process_price(
                price,
                timestamp
            )

        # =================================================
        # HEARTBEAT
        # =================================================

        elif (
            payload_type ==
            ProtoHeartbeatEvent().payloadType
        ):

            pass

        # =================================================
        # ERROR
        # =================================================

        elif (
            payload_type ==
            ProtoErrorRes().payloadType
        ):

            payload = Protobuf.extract(message)

            print("")
            print("==========================================")
            print("CTRADER ERROR")
            print("==========================================")

            print(payload)

        else:

            print(
                "OTHER MESSAGE:",
                payload_type
            )

    except Exception as e:

        print("")
        print("==========================================")
        print("MESSAGE HANDLER ERROR")
        print("==========================================")

        print(repr(e))


# =========================================================
# DISCONNECTED
# =========================================================

def disconnected(client, reason):

    print("")
    print("==========================================")
    print("DISCONNECTED FROM CTRADER")
    print("==========================================")

    print("Reason:", reason)


# =========================================================
# ERROR HANDLER
# =========================================================

def on_error(failure):

    print("")
    print("==========================================")
    print("CTRADER CONNECTION ERROR")
    print("==========================================")

    print(failure)


# =========================================================
# CALLBACKS
# =========================================================

client.setConnectedCallback(
    connected
)

client.setDisconnectedCallback(
    disconnected
)

client.setMessageReceivedCallback(
    on_message
)


# =========================================================
# START
# =========================================================

print("")
print("==========================================")
print("AYMAN TRADER")
print("==========================================")

print("Starting cTrader DEMO connection...")

client.startService()

reactor.run()
