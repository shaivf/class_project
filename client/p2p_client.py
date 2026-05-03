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
    parser = argparse.ArgumentParser(description="Send a file with reliable UDP.")
    parser.add_argument("file_path", help="Path of the file to send.")
    parser.add_argument("--host", default="127.0.0.1", help="Server host.")
    parser.add_argument("--port", type=int, default=9001, help="Server UDP port.")
    parser.add_argument("--timeout", type=float, default=0.5, help="ACK timeout in seconds.")
    parser.add_argument("--retries", type=int, default=20, help="Max retries per packet.")
    parser.add_argument(
        "--drop-rate",
        type=float,
        default=0.0,
        help="Simulated sender packet loss rate, for example 0.1.",
    )
    parser.add_argument("--log", default=str(ROOT / "logs" / "communication.csv"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server_addr = (args.host, args.port)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        endpoint = ReliableUdp(
            sock=sock,
            timeout=args.timeout,
            max_retries=args.retries,
            drop_rate=args.drop_rate,
            logger=CsvLogger(args.log),
        )
        stats = endpoint.send_file(args.file_path, server_addr)

    print(f"Sent: {stats.filename}")
    print(f"Bytes: {stats.bytes}")
    print(f"Duration: {stats.seconds:.3f}s")
    print(f"Throughput: {stats.kib_per_second:.2f} KiB/s")
    print(f"Retransmissions: {stats.retries}")
    print(f"Simulated drops: {stats.drops}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
