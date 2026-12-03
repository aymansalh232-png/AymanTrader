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
# GLOBAL VARIABLES
# =========================================================

account_id = None
eurusd_symbol_id = None

current_minute = None

candle_open = None
candle_high = None
candle_low = None
candle_close = None


# =========================================================
# CLIENT
# =========================================================

client = Client(
    HOST,
    PORT,
    TcpProtocol
)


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

    global account_id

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
# PROCESS 1M CANDLE
# =========================================================

def process_price(price, timestamp):

    global current_minute
    global candle_open
    global candle_high
    global candle_low
    global candle_close

    try:

        # -------------------------------------------------
        # TIMESTAMP
        # -------------------------------------------------

        if timestamp:

            dt = datetime.fromtimestamp(
                timestamp / 1000
            )

        else:

            dt = datetime.now()

        minute_key = dt.strftime(
            "%Y-%m-%d %H:%M"
        )

        # -------------------------------------------------
        # FIRST CANDLE
        # -------------------------------------------------

        if current_minute is None:

            current_minute = minute_key

            candle_open = price
            candle_high = price
            candle_low = price
            candle_close = price

            print("")
            print("==========================================")
            print("1M CANDLE STARTED")
            print("Time:", current_minute)
            print("Open:", candle_open)
            print("High:", candle_high)
            print("Low:", candle_low)
            print("Close:", candle_close)
            print("==========================================")

            return

        # -------------------------------------------------
        # SAME MINUTE
        # -------------------------------------------------

        if minute_key == current_minute:

            if price > candle_high:
                candle_high = price

            if price < candle_low:
                candle_low = price

            candle_close = price

        # -------------------------------------------------
        # NEW MINUTE
        # -------------------------------------------------

        else:

            print("")
            print("==========================================")
            print("1M CANDLE CLOSED")
            print("Time:", current_minute)
            print("Open:", candle_open)
            print("High:", candle_high)
            print("Low:", candle_low)
            print("Close:", candle_close)
            print("==========================================")

            # Start new candle

            current_minute = minute_key

            candle_open = price
            candle_high = price
            candle_low = price
            candle_close = price

            print("")
            print("==========================================")
            print("1M CANDLE STARTED")
            print("Time:", current_minute)
            print("Open:", candle_open)
            print("==========================================")


    except Exception as e:

        print("")
        print("==========================================")
        print("CANDLE ERROR")
        print("==========================================")
        print(repr(e))


# =========================================================
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    global account_id
    global eurusd_symbol_id

    try:

        payload_type = message.payloadType

        print("")
        print(
            "MESSAGE RECEIVED | payloadType:",
            payload_type
        )

        # =================================================
        # APPLICATION AUTH
        # =================================================

        if (
            payload_type
            == ProtoOAApplicationAuthRes().payloadType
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
            payload_type
            == ProtoOAGetAccountListByAccessTokenRes().payloadType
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
            payload_type
            == ProtoOAAccountAuthRes().payloadType
        ):

            print("")
            print("==========================================")
            print("ACCOUNT AUTHORIZED")
            print("Account ID:", account_id)
            print("==========================================")

            print("")
            print("CTRADER CONNECTION SUCCESS")
            print("DEMO ACCOUNT READY")

            request_symbols()

        # =================================================
        # SYMBOL LIST
        # =================================================

        elif (
            payload_type
            == ProtoOASymbolsListRes().payloadType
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
            payload_type
            == ProtoOASpotEvent().payloadType
        ):

            payload = Protobuf.extract(message)

            print("")
            print("==========================================")
            print("SPOT EVENT RECEIVED")
            print("==========================================")

            bid = None
            ask = None

            # ------------------------------------------------
            # BID
            # ------------------------------------------------

            if payload.HasField("bid"):

                bid = payload.bid / 100000

                print(
                    "Raw Bid:",
                    payload.bid
                )

            # ------------------------------------------------
            # ASK
            # ------------------------------------------------

            if payload.HasField("ask"):

                ask = payload.ask / 100000

                print(
                    "Raw Ask:",
                    payload.ask
                )

            # ------------------------------------------------
            # TIMESTAMP
            # ------------------------------------------------

            if payload.HasField("timestamp"):

                timestamp = payload.timestamp

                print(
                    "Raw Timestamp:",
                    timestamp
                )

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

                price = (bid + ask) / 2

            elif bid is not None:

                price = bid

            elif ask is not None:

                price = ask

            else:

                print("NO BID/ASK")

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
            print("LIVE PRICE:", price)
            print("Bid:", bid)
            print("Ask:", ask)
            print("Spread:", spread)
            print("Timestamp:", timestamp)

            # ------------------------------------------------
            # BUILD 1M CANDLE
            # ------------------------------------------------

            process_price(
                price,
                timestamp
            )

        # =================================================
        # HEARTBEAT
        # =================================================

        elif (
            payload_type
            == ProtoHeartbeatEvent().payloadType
        ):

            print("HEARTBEAT RECEIVED")

        # =================================================
        # ERROR
        # =================================================

        elif (
            payload_type
            == ProtoErrorRes().payloadType
        ):

            payload = Protobuf.extract(message)

            print("")
            print("==========================================")
            print("CTRADER ERROR")
            print("==========================================")

            print(payload)

        # =================================================
        # OTHER
        # =================================================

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
# ERROR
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
