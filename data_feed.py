import os
import time

from ctrader_open_api import Client
from ctrader_open_api import EndPoints
from ctrader_open_api import TcpProtocol
from ctrader_open_api import Auth


# =========================================================
# CONFIG
# =========================================================

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID")
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET")

HOST = EndPoints.PROTOBUF_LIVE_HOST
PORT = EndPoints.PROTOBUF_PORT


# =========================================================
# CHECK CONFIG
# =========================================================

if not CLIENT_ID:
    raise RuntimeError(
        "CTRADER_CLIENT_ID is missing"
    )

if not CLIENT_SECRET:
    raise RuntimeError(
        "CTRADER_CLIENT_SECRET is missing"
    )


# =========================================================
# CREATE CLIENT
# =========================================================

client = Client(
    HOST,
    PORT,
    TcpProtocol
)


# =========================================================
# CONNECTION EVENTS
# =========================================================

def connected(client):

    print("")
    print("=" * 50)
    print("CONNECTED TO CTRADER")
    print("=" * 50)

    print(
        "Connection successful."
    )

    print(
        "Client ID:",
        CLIENT_ID
    )

    print("")
    print(
        "Waiting for account authorization..."
    )


def disconnected(client, reason):

    print("")
    print(
        "Disconnected from cTrader."
    )

    print(
        "Reason:",
        reason
    )


def on_error(client, error):

    print("")
    print(
        "cTrader ERROR:"
    )

    print(
        error
    )


# =========================================================
# MAIN
# =========================================================

client.setConnectedCallback(
    connected
)

client.setDisconnectedCallback(
    disconnected
)

client.setErrorCallback(
    on_error
)


print("")
print("=" * 50)
print("AYMAN EUR/USD DATA FEED")
print("=" * 50)

print(
    "Connecting to cTrader..."
)

client.startService()

print(
    "Service started."
)

print(
    "Process is running..."
)


while True:

    time.sleep(10)
