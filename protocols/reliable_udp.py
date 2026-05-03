"""Small Reliable UDP implementation based on stop-and-wait ARQ."""

from __future__ import annotations

import csv
import json
import random
import socket
import struct
import time
import zlib
from dataclasses import dataclass
from pathlib import Path


MAGIC = b"RUDP"
VERSION = 1
HEADER = struct.Struct("!4sBBIII")
MAX_PACKET = 1400
CHUNK_SIZE = MAX_PACKET - HEADER.size

START, DATA, ACK, END = 1, 2, 3, 4


@dataclass(frozen=True)
class Packet:
    type: int
    seq: int
    total: int = 0
    payload: bytes = b""


@dataclass
class Stats:
    filename: str
    bytes: int = 0
    sent: int = 0
    received: int = 0
    retries: int = 0
    drops: int = 0
    started_at: float = 0.0
    ended_at: float = 0.0

    @property
    def seconds(self) -> float:
        return max(0.0, self.ended_at - self.started_at)

    @property
    def kib_per_second(self) -> float:
        return 0.0 if self.seconds == 0 else self.bytes / 1024 / self.seconds


def pack(packet: Packet) -> bytes:
    checksum = zlib.crc32(packet.payload) & 0xFFFFFFFF
    return HEADER.pack(MAGIC, VERSION, packet.type, packet.seq, packet.total, checksum) + packet.payload


def unpack(data: bytes) -> Packet:
    if len(data) < HEADER.size:
        raise ValueError("short packet")
    magic, version, packet_type, seq, total, checksum = HEADER.unpack(data[: HEADER.size])
    payload = data[HEADER.size :]
    if magic != MAGIC or version != VERSION:
        raise ValueError("invalid protocol")
    if zlib.crc32(payload) & 0xFFFFFFFF != checksum:
        raise ValueError("checksum mismatch")
    return Packet(packet_type, seq, total, payload)


class CsvLogger:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("timestamp,event,seq,bytes,rtt_ms,retries\n", encoding="utf-8")

    def write(self, event: str, seq: int, size: int = 0, rtt_ms: float | None = None, retries: int = 0) -> None:
        with self.path.open("a", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow([
                f"{time.time():.6f}",
                event,
                seq,
                size,
                "" if rtt_ms is None else f"{rtt_ms:.3f}",
                retries,
            ])


class ReliableUdp:
    def __init__(
        self,
        sock: socket.socket,
        timeout: float = 0.5,
        max_retries: int = 20,
        drop_rate: float = 0.0,
        logger: CsvLogger | None = None,
    ):
        if not 0 <= drop_rate < 1:
            raise ValueError("drop_rate must be in [0, 1)")
        self.sock = sock
        self.timeout = timeout
        self.max_retries = max_retries
        self.drop_rate = drop_rate
        self.logger = logger
        self.sock.settimeout(timeout)

    def send_file(self, file_path: str | Path, addr: tuple[str, int]) -> Stats:
        path = Path(file_path)
        total_bytes = path.stat().st_size
        total = max(1, (total_bytes + CHUNK_SIZE - 1) // CHUNK_SIZE)
        stats = Stats(path.name, bytes=total_bytes, started_at=time.time())

        meta = json.dumps({"name": path.name, "size": total_bytes, "total": total}).encode()
        stats.retries += self._send_until_ack(Packet(START, 0, total, meta), addr, stats)

        with path.open("rb") as file:
            for seq in range(1, total + 1):
                stats.retries += self._send_until_ack(Packet(DATA, seq, total, file.read(CHUNK_SIZE)), addr, stats)

        stats.retries += self._send_until_ack(Packet(END, total + 1, total), addr, stats)
        stats.ended_at = time.time()
        return stats

    def receive_file(self, output_dir: str | Path) -> Stats:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        stats: Stats | None = None
        file = None
        expected = 1

        try:
            while True:
                packet, addr = self._recv_packet()

                if packet.type == START:
                    meta = json.loads(packet.payload.decode("utf-8"))
                    filename = Path(meta["name"]).name
                    file = (output / filename).open("wb")
                    stats = Stats(filename, started_at=time.time())
                    expected = 1
                    self._ack(packet.seq, addr)
                    self._log("recv_start", packet.seq)
                    continue

                if stats is None or file is None:
                    self._ack(packet.seq, addr)
                    continue

                if packet.type == DATA:
                    if packet.seq == expected:
                        file.write(packet.payload)
                        stats.bytes += len(packet.payload)
                        stats.received += 1
                        expected += 1
                        self._log("recv_data", packet.seq, len(packet.payload))
                    self._ack(packet.seq, addr)
                    continue

                if packet.type == END:
                    self._ack(packet.seq, addr)
                    stats.ended_at = time.time()
                    self._log("recv_end", packet.seq)
                    return stats
        finally:
            if file:
                file.close()

    def _send_until_ack(self, packet: Packet, addr: tuple[str, int], stats: Stats) -> int:
        data = pack(packet)
        retries = 0
        for _ in range(self.max_retries + 1):
            sent_at = time.time()
            if random.random() >= self.drop_rate:
                self.sock.sendto(data, addr)
                stats.sent += 1
                self._log("send", packet.seq, len(packet.payload))
            else:
                stats.drops += 1
                self._log("drop", packet.seq, len(packet.payload))

            try:
                ack, source = self._recv_packet()
                if source == addr and ack.type == ACK and ack.seq == packet.seq:
                    self._log("ack", packet.seq, rtt_ms=(time.time() - sent_at) * 1000, retries=retries)
                    return retries
            except (socket.timeout, ConnectionResetError):
                pass

            retries += 1
            self._log("timeout", packet.seq, retries=retries)

        raise TimeoutError(f"no ACK for seq={packet.seq}")

    def _recv_packet(self) -> tuple[Packet, tuple[str, int]]:
        while True:
            data, addr = self.sock.recvfrom(MAX_PACKET)
            try:
                return unpack(data), addr
            except ValueError:
                self._log("bad_packet", -1, len(data))

    def _ack(self, seq: int, addr: tuple[str, int]) -> None:
        self.sock.sendto(pack(Packet(ACK, seq)), addr)
        self._log("ack_sent", seq)

    def _log(self, event: str, seq: int, size: int = 0, rtt_ms: float | None = None, retries: int = 0) -> None:
        if self.logger:
            self.logger.write(event, seq, size, rtt_ms, retries)
