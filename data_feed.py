import os
from twisted.internet import reactor

from ctrader_open_api import Client
from ctrader_open_api import Protobuf
from ctrader_open_api import TcpProtocol
from ctrader_open_api import EndPoints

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
)


# =========================================================
# CONFIG
# =========================================================

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN")


# =========================================================
# CHECK SECRETS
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
    EndPoints.PROTOBUF_LIVE_HOST,
    EndPoints.PROTOBUF_PORT,
    TcpProtocol
)


# =========================================================
# VARIABLES
# =========================================================

account_id = None


# =========================================================
# ERROR CALLBACK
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
# SEND APPLICATION AUTH
# =========================================================

def authenticate_application():

    print("")
    print("Authorizing application...")

    request = ProtoOAApplicationAuthReq()

    request.clientId = CLIENT_ID
    request.clientSecret = CLIENT_SECRET

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# GET ACCOUNT LIST
# =========================================================

def get_accounts():

    print("")
    print("Requesting authorized accounts...")

    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    deferred = client.send(request)

    deferred.addErrback(on_error)


# =========================================================
# AUTHORIZE ACCOUNT
# =========================================================

def authenticate_account():

    global account_id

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

def send_heartbeat():

    request = ProtoHeartbeatEvent()

    deferred = client.send(request)

    deferred.addErrback(on_error)

    # cTrader recommends keeping the connection alive
    # by sending heartbeat events every 10 seconds.
    reactor.callLater(10, send_heartbeat)


# =========================================================
# CONNECTED
# =========================================================

def connected(client):

    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER")
    print("==========================================")

    # Start heartbeat after connection
    reactor.callLater(5, send_heartbeat)

    # Application authorization must happen
    # before other API requests.
    reactor.callLater(1, authenticate_application)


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
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    global account_id

    payload = Protobuf.extract(message)


    # -----------------------------------------------------
    # APPLICATION AUTH SUCCESS
    # -----------------------------------------------------

    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:

        print("")
        print("==========================================")
        print("OK: APPLICATION AUTHORIZED")
        print("==========================================")

        reactor.callLater(1, get_accounts)

        return


    # -----------------------------------------------------
    # ACCOUNT LIST
    # -----------------------------------------------------

    if message.payloadType == ProtoOAGetAccountListByAccessTokenRes().payloadType:

        print("")
        print("==========================================")
        print("AUTHORIZED ACCOUNTS")
        print("==========================================")

        accounts = payload.ctidTraderAccount

        if len(accounts) == 0:

            print("")
            print("NO AUTHORIZED ACCOUNTS FOUND")

            reactor.stop()

            return

        account = accounts[0]

        account_id = account.ctidTraderAccountId

        print("Account ID:", account_id)

        reactor.callLater(1, authenticate_account)

        return


    # -----------------------------------------------------
    # ACCOUNT AUTH SUCCESS
    # -----------------------------------------------------

    if message.payloadType == ProtoOAAccountAuthRes().payloadType:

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
        print("EUR/USD DATA CONNECTION READY")

        # Keep process alive.
        # We will add market-data subscription next.

        return


    # -----------------------------------------------------
    # ERROR RESPONSE
    # -----------------------------------------------------

    if message.payloadType == ProtoErrorRes().payloadType:

        print("")
        print("==========================================")
        print("CTRADER API ERROR")
        print("==========================================")

        print("Error code:", payload.errorCode)

        if hasattr(payload, "description"):
            print("Description:", payload.description)

        # Don't immediately kill the process here.
        # The connection may still be usable.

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

print("Starting cTrader connection...")

print("")

client.startService()

reactor.run()
