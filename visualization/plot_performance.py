from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create an SVG chart from transfer logs.")
    parser.add_argument("--log", default=str(ROOT / "logs" / "communication.csv"))
    parser.add_argument("--output", default=str(ROOT / "logs" / "performance.svg"))
    return parser.parse_args()


def read_log(path: Path) -> tuple[list[int], list[float], Counter[str]]:
    seqs, rtts, events = [], [], Counter()
    with path.open("r", newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            event = row.get("event")
            if not event:
                continue
            events[event] += 1
            if event == "ack" and row.get("rtt_ms"):
                seqs.append(int(row["seq"]))
                rtts.append(float(row["rtt_ms"]))
    return seqs, rtts, events


def scale(value: float, high: float, size: int) -> float:
    return 0 if high <= 0 else value / high * size


def main() -> int:
    args = parse_args()
    seqs, rtts, events = read_log(Path(args.log))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    width, height = 880, 520
    left, top, chart_w, chart_h = 70, 70, 730, 190
    max_seq, max_rtt = max(seqs, default=1), max(rtts, default=1)
    points = " ".join(
        f"{left + scale(seq, max_seq, chart_w):.1f},{top + chart_h - scale(rtt, max_rtt, chart_h):.1f}"
        for seq, rtt in zip(seqs, rtts)
    )

    labels = ["send", "ack", "timeout", "drop", "bad_packet"]
    values = [events[label] for label in labels]
    max_value = max(values, default=1)
    bars = []
    for index, (label, value) in enumerate(zip(labels, values)):
        x, base, bar_w = left + index * 140, 450, 95
        h = scale(value, max_value, 120)
        bars.append(
            f'<rect x="{x}" y="{base - h:.1f}" width="{bar_w}" height="{h:.1f}" fill="#2563eb"/>'
            f'<text x="{x + bar_w / 2}" y="{base + 22}" text-anchor="middle">{label}</text>'
            f'<text x="{x + bar_w / 2}" y="{base - h - 8:.1f}" text-anchor="middle">{value}</text>'
        )

    output.write_text(
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">
<rect width="100%" height="100%" fill="#f8fafc"/>
<text x="{width / 2}" y="34" text-anchor="middle" font-size="22">Reliable UDP Performance</text>
<text x="{left}" y="58" font-size="15">ACK RTT</text>
<rect x="{left}" y="{top}" width="{chart_w}" height="{chart_h}" fill="white" stroke="#cbd5e1"/>
<polyline points="{points}" fill="none" stroke="#dc2626" stroke-width="2"/>
<text x="{left}" y="325" font-size="15">Events</text>
<rect x="{left}" y="330" width="{chart_w}" height="120" fill="white" stroke="#cbd5e1"/>
{"".join(bars)}
</svg>
""",
        encoding="utf-8",
    )
    print(f"Saved chart to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
