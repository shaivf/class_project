from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from protocols.reliable_udp import CsvLogger, ReliableUdp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Receive files with reliable UDP.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host.")
    parser.add_argument("--port", type=int, default=9001, help="Bind UDP port.")
    parser.add_argument("--output", default=str(ROOT / "received"), help="Output directory.")
    parser.add_argument("--timeout", type=float, default=5.0, help="Socket timeout in seconds.")
    parser.add_argument("--log", default=str(ROOT / "logs" / "communication.csv"))
    parser.add_argument(
        "--once",
        action="store_true",
        help="Exit after receiving one file. Default is to keep listening.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    bind_addr = (args.host, args.port)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(bind_addr)
        endpoint = ReliableUdp(
            sock=sock,
            timeout=args.timeout,
            logger=CsvLogger(args.log),
        )
        print(f"Reliable UDP server listening on {args.host}:{args.port}")
        print(f"Received files will be stored in {args.output}")

        while True:
            try:
                stats = endpoint.receive_file(args.output)
                print(
                    f"Received {stats.filename}: {stats.bytes} bytes, "
                    f"{stats.seconds:.3f}s, {stats.kib_per_second:.2f} KiB/s"
                )
            except socket.timeout:
                continue

            if args.once:
                break

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
