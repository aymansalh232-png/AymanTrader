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
    ProtoHeartbeatEvent,
)


CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN")


if not CLIENT_ID:
    raise RuntimeError("CTRADER_CLIENT_ID is missing")

if not CLIENT_SECRET:
    raise RuntimeError("CTRADER_CLIENT_SECRET is missing")

if not ACCESS_TOKEN:
    raise RuntimeError("CTRADER_ACCESS_TOKEN is missing")


client = Client(
    EndPoints.PROTOBUF_LIVE_HOST,
    EndPoints.PROTOBUF_PORT,
    TcpProtocol
)


account_id = None


def on_error(error):

    print("")
    print("==========================================")
    print("CTRADER ERROR")
    print("==========================================")
    print(error)

    reactor.stop()


def send_application_auth():

    print("")
    print("Authorizing application...")

    request = ProtoOAApplicationAuthReq()

    request.clientId = CLIENT_ID
    request.clientSecret = CLIENT_SECRET

    deferred = client.send(request)
    deferred.addErrback(on_error)


def send_account_list():

    print("")
    print("Requesting authorized accounts...")

    request = ProtoOAGetAccountListByAccessTokenReq()

    request.accessToken = ACCESS_TOKEN

    deferred = client.send(request)
    deferred.addErrback(on_error)


def send_account_auth():

    global account_id

    print("")
    print("Authorizing trading account...")
    print("Account ID:", account_id)

    request = ProtoOAAccountAuthReq()

    request.ctidTraderAccountId = int(account_id)
    request.accessToken = ACCESS_TOKEN

    deferred = client.send(request)
    deferred.addErrback(on_error)


def send_heartbeat():

    request = ProtoHeartbeatEvent()

    deferred = client.send(request)
    deferred.addErrback(on_error)

    reactor.callLater(10, send_heartbeat)


def connected(client):

    print("")
    print("==========================================")
    print("CONNECTED TO CTRADER")
    print("==========================================")

    send_application_auth()


def disconnected(client, reason):

    print("")
    print("Disconnected from cTrader")
    print("Reason:", reason)


def on_message(client, message):

    global account_id

    payload = Protobuf.extract(message)

    # -----------------------------------------
    # APPLICATION AUTH
    # -----------------------------------------

    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:

        print("")
        print("OK: APPLICATION AUTHORIZED")

        reactor.callLater(1, send_account_list)

        return


    # -----------------------------------------
    # ACCOUNT LIST
    # -----------------------------------------

    if message.payloadType == ProtoOAGetAccountListByAccessTokenRes().payloadType:

        accounts = payload.ctidTraderAccount

        print("")
        print("==========================================")
        print("AUTHORIZED ACCOUNTS")
        print("==========================================")

        if len(accounts) == 0:

            print("NO AUTHORIZED ACCOUNTS FOUND")

            reactor.stop()
            return

        account_id = accounts[0].ctidTraderAccountId

        print("Account ID:", account_id)

        reactor.callLater(1, send_account_auth)

        return


    # -----------------------------------------
    # ACCOUNT AUTH
    # -----------------------------------------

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

        reactor.callLater(1, send_heartbeat)

        return


    # -----------------------------------------
    # ERROR
    # -----------------------------------------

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


client.setConnectedCallback(connected)
client.setDisconnectedCallback(disconnected)
client.setMessageReceivedCallback(on_message)


print("")
print("==========================================")
print("AYMAN TRADER")
print("==========================================")

print("Starting cTrader connection...")

client.startService()

reactor.run()
