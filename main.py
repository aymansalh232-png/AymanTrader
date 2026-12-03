import platform
import sys
import time
from datetime import datetime, timezone


def log(message=""):
    print(message, flush=True)


def main():
    log("==========================================")
    log("AYMAN TRADER")
    log("==========================================")
    log("")
    log("STARTING PYTHON")
    log(f"Python version: {sys.version.split()[0]}")
    log(f"Platform: {platform.system()} {platform.release()}")
    log(f"UTC time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    log("")

    log("LIVE LOG TEST (one line per second)...")
    for i in range(1, 6):
        time.sleep(1)
        log(f"tick {i}/5")

    log("")
    log("PHASE 1 SUCCESS: GITHUB ACTIONS + PYTHON OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        sys.exit(1)
