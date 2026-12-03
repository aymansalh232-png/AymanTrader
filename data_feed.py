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
# CHECK
# =========================================================

if not CLIENT_ID:
    raise RuntimeError("CTRADER_CLIENT_ID is missing")

if not CLIENT_SECRET:
    raise RuntimeError("CTRADER_CLIENT_SECRET is missing")

if not ACCESS_TOKEN:
    raise RuntimeError("CTRADER_ACCESS_TOKEN is missing")


# =========================================================
# CLIENT
# =========================================================

client = Client(
    HOST,
    PORT,
    TcpProtocol
)


# =========================================================
# VARIABLES
# =========================================================

account_id = None
eurusd_symbol_id = None

current_minute = None

candle_open = None
candle_high = None
candle_low = None
candle_close = None


# =========================================================
# ERROR
# =========================================================

def on_error(error):

    print("")
    print("==========================================")
    print("CTRADER ERROR")
    print("==========================================")

    print(error)

    try:
        reactor.stop()
    except:
        pass


# =========================================================
# CONNECTED
# =========================================================

def connected(client):

    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER DEMO")
    print("==========================================")

    print("")
    print("Authorizing application...")

    request = ProtoOAApplicationAuthReq()

    request.clientId = CLIENT_ID
    request.clientSecret = CLIENT_SECRET

    d = client.send(request)
    d.addErrback(on_error)


# =========================================================
# GET ACCOUNTS
# =========================================================

def get_accounts():

    print("")
    print("Requesting authorized accounts...")

    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    d = client.send(request)
    d.addErrback(on_error)


# =========================================================
# AUTHORIZE ACCOUNT
# =========================================================

def authorize_account():

    print("")
    print("Authorizing trading account...")

    print("Account ID:", account_id)

    request = ProtoOAAccountAuthReq()

    request.ctidTraderAccountId = int(account_id)
    request.accessToken = ACCESS_TOKEN

    d = client.send(request)
    d.addErrback(on_error)


# =========================================================
# REQUEST SYMBOLS
# =========================================================

def request_symbols():

    print("")
    print("Requesting symbols...")

    request = ProtoOASymbolsListReq()

    request.ctidTraderAccountId = int(account_id)
    request.includeArchivedSymbols = False

    d = client.send(request)
    d.addErrback(on_error)


# =========================================================
# SUBSCRIBE EUR/USD
# =========================================================

def subscribe_eurusd():

    global eurusd_symbol_id

    print("")
    print("==========================================")
    print("EUR/USD SYMBOL FOUND")
    print("==========================================")

    print("Symbol ID:", eurusd_symbol_id)

    print("")
    print("Subscribing to EUR/USD prices...")

    request = ProtoOASubscribeSpotsReq()

    request.ctidTraderAccountId = int(account_id)

    request.symbolId.append(
        int(eurusd_symbol_id)
    )

    request.subscribeToSpotTimestamp = True

    d = client.send(request)
    d.addErrback(on_error)


# =========================================================
# PROCESS 1 MINUTE CANDLE
# =========================================================

def process_price(price, timestamp):

    global current_minute

    global candle_open
    global candle_high
    global candle_low
    global candle_close


    # -----------------------------------------------------
    # CONVERT TIMESTAMP
    # -----------------------------------------------------

    dt = datetime.fromtimestamp(
        timestamp / 1000
    )

    minute_key = dt.strftime(
        "%Y-%m-%d %H:%M"
    )


    # -----------------------------------------------------
    # FIRST PRICE
    # -----------------------------------------------------

    if current_minute is None:

        current_minute = minute_key

        candle_open = price
        candle_high = price
        candle_low = price
        candle_close = price

        return


    # -----------------------------------------------------
    # NEW MINUTE
    # -----------------------------------------------------

    if minute_key != current_minute:

        print("")
        print("==========================================")
        print("1M CANDLE CLOSED")
        print("==========================================")

        print("Time:", current_minute)

        print("Open :", candle_open)
        print("High :", candle_high)
        print("Low  :", candle_low)
        print("Close:", candle_close)

        print(
            "Change:",
            candle_close - candle_open
        )


        # -------------------------------------------------
        # START NEW CANDLE
        # -------------------------------------------------

        current_minute = minute_key

        candle_open = price
        candle_high = price
        candle_low = price
        candle_close = price

        return


    # -----------------------------------------------------
    # UPDATE CURRENT CANDLE
    # -----------------------------------------------------

    if price > candle_high:
        candle_high = price

    if price < candle_low:
        candle_low = price

    candle_close = price


# =========================================================
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    global account_id
    global eurusd_symbol_id

    payload = Protobuf.extract(message)


    # =====================================================
    # APPLICATION AUTH
    # =====================================================

    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:

        print("")
        print("==========================================")
        print("OK: APPLICATION AUTHORIZED")
        print("==========================================")

        reactor.callLater(
            1,
            get_accounts
        )

        return


    # =====================================================
    # ACCOUNT LIST
    # =====================================================

    if message.payloadType == ProtoOAGetAccountListByAccessTokenRes().payloadType:

        print("")
        print("==========================================")
        print("AUTHORIZED ACCOUNTS")
        print("==========================================")

        accounts = payload.ctidTraderAccount

        if len(accounts) == 0:

            print("NO AUTHORIZED ACCOUNTS FOUND")

            reactor.stop()

            return

        account_id = accounts[0].ctidTraderAccountId

        print(
            "Account ID:",
            account_id
        )

        reactor.callLater(
            1,
            authorize_account
        )

        return


    # =====================================================
    # ACCOUNT AUTH
    # =====================================================

    if message.payloadType == ProtoOAAccountAuthRes().payloadType:

        print("")
        print("==========================================")
        print("ACCOUNT AUTHORIZED")
        print("==========================================")

        print(
            "Account ID:",
            payload.ctidTraderAccountId
        )

        print("")
        print("Requesting EUR/USD symbol...")

        reactor.callLater(
            1,
            request_symbols
        )

        return


    # =====================================================
    # SYMBOL LIST
    # =====================================================

    if message.payloadType == ProtoOASymbolsListRes().payloadType:

        print("")
        print("Searching for EUR/USD...")

        symbols = payload.symbol

        found = False

        for symbol in symbols:

            name = ""

            if hasattr(
                symbol,
                "symbolName"
            ):

                name = symbol.symbolName

            if hasattr(
                symbol,
                "description"
            ):

                if not name:

                    name = symbol.description

            normalized = (
                name
                .upper()
                .replace("/", "")
                .replace("_", "")
            )

            if (
                normalized == "EURUSD"
                or normalized.startswith("EURUSD")
            ):

                eurusd_symbol_id = symbol.symbolId

                found = True

                break


        if not found:

            print("")
            print("EUR/USD WAS NOT FOUND")

            reactor.stop()

            return


        reactor.callLater(
            1,
            subscribe_eurusd
        )

        return


    # =====================================================
    # SPOT EVENT
    # =====================================================

    if message.payloadType == ProtoOASpotEvent().payloadType:

        bid = None
        ask = None


        if payload.HasField("bid"):

            bid = payload.bid / 100000


        if payload.HasField("ask"):

            ask = payload.ask / 100000


        if bid is None:

            return


        # -------------------------------------------------
        # MID PRICE
        # -------------------------------------------------

        if ask is not None:

            price = (
                bid + ask
            ) / 2

        else:

            price = bid


        timestamp = payload.timestamp

        if timestamp == 0:

            timestamp = int(
                time.time() * 1000
            )


        # -------------------------------------------------
        # PROCESS CANDLE
        # -------------------------------------------------

        process_price(
            price,
            timestamp
        )

        return


    # =====================================================
    # HEARTBEAT
    # =====================================================

    if message.payloadType == ProtoHeartbeatEvent().payloadType:

        return


    # =====================================================
    # ERROR
    # =====================================================

    if message.payloadType == ProtoErrorRes().payloadType:

        print("")
        print("==========================================")
        print("CTRADER API ERROR")
        print("==========================================")

        print(
            "Error code:",
            payload.errorCode
        )

        if hasattr(
            payload,
            "description"
        ):

            print(
                "Description:",
                payload.description
            )

        return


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

print("")

client.startService()

reactor.run()
