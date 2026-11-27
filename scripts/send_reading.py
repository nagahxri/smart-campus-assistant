"""Push one sensor reading to a running app (SENSOR_MODE=ingest).

Usage (any OS, from the repo root):
    uv run python scripts/send_reading.py HS-101 0.0
    uv run python scripts/send_reading.py HS-101 1.0 --device-id psoc-e84-livelab

This is (a) a manual test tool and (b) the starting template for the real
hardware bridge: once we know how the PSoC Edge E84 / Live Lab delivers data,
replace the command-line value with the real signal and keep the HTTP part.
Uses only the standard library.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("room_id")
    parser.add_argument("value", type=float, help="presence 0.0 (nobody) .. 1.0 (someone)")
    parser.add_argument("--device-id", default="manual-cli")
    parser.add_argument("--url", default=f"http://{settings.host}:{settings.port}")
    args = parser.parse_args()

    body = json.dumps(
        {
            "room_id": args.room_id,
            "sensor_type": "presence",
            "value": args.value,
            "device_id": args.device_id,
        }
    ).encode()
    request = urllib.request.Request(  # noqa: S310 - URL is a local dev server
        f"{args.url}/api/v1/sensors/readings",
        data=body,
        headers={"Content-Type": "application/json", "X-Ingest-Token": settings.ingest_token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            print(response.status, response.read().decode())
            return 0
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode()}", file=sys.stderr)
    except urllib.error.URLError as exc:
        print(f"Cannot reach {args.url} - is the app running? ({exc.reason})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
