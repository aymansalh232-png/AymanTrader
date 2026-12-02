import os
from twisted.internet import reactor

from ctrader_open_api import Client
from ctrader_open_api import EndPoints
from ctrader_open_api import TcpProtocol
from ctrader_open_api import Protobuf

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
# SETTINGS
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
# ERROR
# =========================================================

def on_error(error):

    print("")
    print("==========================================")
    print("CTRADER ERROR")
    print("==========================================")
    print(error)

    reactor.stop()


# =========================================================
# CONNECTED
# =========================================================

def connected(client):

    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER")
    print("==========================================")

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
    print("Disconnected from cTrader")
    print("Reason:", reason)


# =========================================================
# MESSAGE RECEIVED
# =========================================================

def on_message(client, message):

    payload = Protobuf.extract(message)

    # -----------------------------------------------------
    # APPLICATION AUTH SUCCESS
    # -----------------------------------------------------

    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:

        print("")
        print("OK: APPLICATION AUTHORIZED")
        print("")

        print("Requesting authorized accounts...")

        request = ProtoOAGetAccountListByAccessTokenReq()
        request.accessToken = ACCESS_TOKEN

        deferred = client.send(request)
        deferred.addErrback(on_error)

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

            print("NO AUTHORIZED ACCOUNTS FOUND")

            reactor.stop()
            return

        account = accounts[0]

        account_id = account.ctidTraderAccountId

        print("Account ID:", account_id)

        print("")
        print("Authorizing trading account...")

        request = ProtoOAAccountAuthReq()

        request.ctidTraderAccountId = account_id
        request.accessToken = ACCESS_TOKEN

        deferred = client.send(request)
        deferred.addErrback(on_error)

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
        print("Next step: EUR/USD MARKET DATA")

        reactor.stop()

        return


    # -----------------------------------------------------
    # CTRADER API ERROR
    # -----------------------------------------------------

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

print("Starting cTrader connection...")

client.startService()

reactor.run()
