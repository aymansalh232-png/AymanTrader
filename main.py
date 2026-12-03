import platform
import sys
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

    try:
        from data_feed import run_phase2
    except Exception as e:
        log(f"ERROR: cannot import data_feed: {type(e).__name__}: {e}")
        return 1

    return run_phase2()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        sys.exit(1)
