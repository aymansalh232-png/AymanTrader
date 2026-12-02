import os
from twisted.internet import reactor

from ctrader_open_api import Client
from ctrader_open_api import EndPoints
from ctrader_open_api import TcpProtocol
from ctrader_open_api import Protobuf

from ctrader_open_api.messages.OpenApiCommonMessages_pb2 import (
    ProtoHeartbeatEvent,
)

from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAApplicationAuthReq,
    ProtoOAApplicationAuthRes,
    ProtoOAGetAccountListByAccessTokenReq,
    ProtoOAGetAccountListByAccessTokenRes,
    ProtoOAAccountAuthReq,
    ProtoOAAccountAuthRes,
    ProtoOAErrorRes,
)


# =========================================================
# CONFIG
# =========================================================

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN")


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
# IMPORTANT
# =========================================================
# الحساب Demo
# لذلك نستخدم DEMO endpoint
# =========================================================

HOST = EndPoints.PROTOBUF_DEMO_HOST
PORT = EndPoints.PROTOBUF_PORT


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
authenticated = False


# =========================================================
# ERROR
# =========================================================

def on_error(error):

    print("")
    print("==========================================")
    print("CTRADER CONNECTION ERROR")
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

    deferred = client.send(request)

    deferred.addErrback(on_error)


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
# GET ACCOUNT LIST
# =========================================================

def get_account_list():

    print("")
    print("Requesting authorized accounts...")

    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    deferred = client.send(request)

    deferred.addErrback(on_error)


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

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# HEARTBEAT
# =========================================================

def heartbeat():

    if not authenticated:
        return

    request = ProtoHeartbeatEvent()

    deferred = client.send(request)

    deferred.addErrback(on_error)

    reactor.callLater(10, heartbeat)


# =========================================================
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    global account_id
    global authenticated

    payload = Protobuf.extract(message)


    # =====================================================
    # APPLICATION AUTH
    # =====================================================

    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:

        print("")
        print("==========================================")
        print("OK: APPLICATION AUTHORIZED")
        print("==========================================")

        # انتظر قليلاً قبل الطلب التالي
        reactor.callLater(1, get_account_list)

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

        print("Account ID:", account_id)

        # ننتظر ثانية قبل AccountAuth
        reactor.callLater(1, authorize_account)

        return


    # =====================================================
    # ACCOUNT AUTH
    # =====================================================

    if message.payloadType == ProtoOAAccountAuthRes().payloadType:

        authenticated = True

        print("")
        print("==========================================")
        print("ACCOUNT AUTHORIZED")
        print("==========================================")

        print("Account ID:", payload.ctidTraderAccountId)

        print("")
        print("******************************************")
        print("CTRADER CONNECTION SUCCESS")
        print("******************************************")

        print("")
        print("DEMO ACCOUNT READY")

        print("")
        print("Starting heartbeat...")

        heartbeat()

        return


    # =====================================================
    # API ERROR
    # =====================================================

    if message.payloadType == ProtoOAErrorRes().payloadType:

        print("")
        print("==========================================")
        print("CTRADER API ERROR")
        print("==========================================")

        print("Error code:", payload.errorCode)

        if hasattr(payload, "description"):
            print("Description:", payload.description)

        reactor.stop()

        return


# =========================================================
# CALLBACKS
# =========================================================

client.setConnectedCallback(connected)

client.setDisconnectedCallback(disconnected)

client.setMessageReceivedCallback(on_message)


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
