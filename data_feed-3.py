import os
import sys

from twisted.internet import reactor

from ctrader_open_api import Client, EndPoints, Protobuf, TcpProtocol
from ctrader_open_api.messages.OpenApiMessages_pb2 import ProtoOAApplicationAuthReq

CONNECT_TIMEOUT_SECONDS = 30
REQUEST_TIMEOUT_SECONDS = 15


def log(message=""):
    print(message, flush=True)


def run_phase2():
    """Phase 2: TCP connection to cTrader Demo + application authorization.
    Returns 0 on success, 1 on failure."""

    client_id = os.environ.get("CTRADER_CLIENT_ID", "").strip()
    client_secret = os.environ.get("CTRADER_CLIENT_SECRET", "").strip()
    access_token = os.environ.get("CTRADER_ACCESS_TOKEN", "").strip()

    log("CHECKING SECRETS (values are never printed)...")
    log(f"CTRADER_CLIENT_ID: {'SET' if client_id else 'MISSING'}")
    log(f"CTRADER_CLIENT_SECRET: {'SET' if client_secret else 'MISSING'}")
    log(f"CTRADER_ACCESS_TOKEN: {'SET' if access_token else 'MISSING'}")
    log("")

    if not client_id or not client_secret:
        log("ERROR: CTRADER_CLIENT_ID / CTRADER_CLIENT_SECRET missing in GitHub Secrets")
        return 1

    state = {"code": 1, "done": False, "watchdog": None}

    client = Client(
        EndPoints.PROTOBUF_DEMO_HOST,
        EndPoints.PROTOBUF_PORT,
        TcpProtocol,
    )

    def finish(code):
        if state["done"]:
            return
        state["done"] = True
        state["code"] = code
        wd = state["watchdog"]
        if wd is not None and wd.active():
            wd.cancel()
        try:
            client.stopService()
        except Exception as e:
            log(f"WARNING: stopService failed: {type(e).__name__}: {e}")
        if reactor.running:
            reactor.stop()

    def on_timeout():
        log("CONNECTION TIMEOUT")
        finish(1)

    def on_app_auth_ok(response):
        try:
            message = Protobuf.extract(response)
            name = type(message).__name__
        except Exception as e:
            log(f"ERROR: cannot read response: {type(e).__name__}: {e}")
            finish(1)
            return

        if "Error" in name:
            code = getattr(message, "errorCode", "?")
            desc = getattr(message, "description", "")
            log(f"ERROR: {name} errorCode={code} description={desc}")
            finish(1)
            return

        log("APPLICATION AUTHORIZED")
        log("")
        log("PHASE 2 SUCCESS: CONNECTED + APPLICATION AUTHORIZED")
        finish(0)

    def on_app_auth_fail(failure):
        log(f"ERROR: application auth request failed: {failure.getErrorMessage()}")
        finish(1)

    def on_connected(c):
        log("CONNECTED")
        log("")
        log("AUTHORIZING APPLICATION...")
        try:
            request = ProtoOAApplicationAuthReq()
            request.clientId = client_id
            request.clientSecret = client_secret
            deferred = c.send(request)
            deferred.addTimeout(REQUEST_TIMEOUT_SECONDS, reactor)
            deferred.addCallbacks(on_app_auth_ok, on_app_auth_fail)
        except Exception as e:
            log(f"ERROR: could not send application auth: {type(e).__name__}: {e}")
            finish(1)

    def on_disconnected(c, reason):
        if not state["done"]:
            log(f"DISCONNECTED: {reason}")
            finish(1)

    def on_message(c, message):
        # Phase 2 ignores unsolicited messages (heartbeats etc.)
        pass

    client.setConnectedCallback(on_connected)
    client.setDisconnectedCallback(on_disconnected)
    client.setMessageReceivedCallback(on_message)

    log(f"CONNECTING TO CTRADER DEMO ({EndPoints.PROTOBUF_DEMO_HOST}:{EndPoints.PROTOBUF_PORT})...")
    state["watchdog"] = reactor.callLater(CONNECT_TIMEOUT_SECONDS, on_timeout)

    try:
        client.startService()
        reactor.run()
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        return 1

    return state["code"]


if __name__ == "__main__":
    sys.exit(run_phase2())
