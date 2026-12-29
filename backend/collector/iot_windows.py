#!/usr/bin/env python3
"""Turn captured IoT packets into the 5-second windows the IoT model reads.

Runs next to the collector, standard library only. Export the packets with
tshark, summarise them, then send the result with indushield_collector.py:

    tshark -r capture.pcap -T fields -E header=y -E separator=, -E quote=d \\
        -E occurrence=f -e frame.time -e ip.dst_host -e tcp.srcport \\
        -e tcp.dstport -e tcp.flags -e tcp.len -e udp.port -e arp.opcode \\
        -e icmp.checksum -e http.request.method -e http.content_length \\
        -e mbtcp.len > packets.csv
    python iot_windows.py packets.csv windows.jsonl \\
        --device-id gateway-1 --source-ip 192.168.1.10 \\
        --timestamp 2026-12-29T11:00:00

The counting follows the ML team's notebook (indushield_iot_model), which
the model depends on: change it only together with a retrained model.
"""

import argparse
import csv
import json
import re
from pathlib import Path


WINDOW_SECONDS = 5
UNIQUE = ("ip.dst_host", "tcp.srcport", "tcp.dstport")
COLUMNS = (
    "frame.time", *UNIQUE, "tcp.flags", "tcp.len", "udp.port", "arp.opcode",
    "icmp.checksum", "http.request.method", "http.content_length",
    "mbtcp.len",
)
TIME = re.compile(r"(.*\d{1,2}:\d{2}:)(\d{2})")
COUNTS = (
    "packets", "bytes", "data_packets", "syn", "rst", "udp", "arp", "icmp",
    "http", "http_bytes", "modbus",
)


def number(value: str) -> float:
    try:
        return int(value, 16) if value.startswith("0x") else float(value)
    except ValueError:
        return 0.0


def summarise(packets) -> list[tuple[str, dict]]:
    """Return (start time text, counts) per window, in order of appearance."""

    windows: dict[str, tuple[dict, dict]] = {}

    for packet in packets:
        packet = {
            name: (packet.get(name) or "0").strip() or "0" for name in COLUMNS
        }
        time = TIME.match(packet["frame.time"])

        if time is None:
            continue

        slot = int(time[2]) // WINDOW_SECONDS * WINDOW_SECONDS
        counts, seen = windows.setdefault(
            f"{time[1]}{slot:02d}",
            (dict.fromkeys(COUNTS, 0), {name: set() for name in UNIQUE}),
        )
        flags = int(number(packet["tcp.flags"]))
        length = number(packet["tcp.len"])

        counts["packets"] += 1
        counts["bytes"] += length
        counts["data_packets"] += length > 0
        counts["syn"] += bool(flags & 2) and not flags & 16
        counts["rst"] += bool(flags & 4)
        counts["udp"] += number(packet["udp.port"]) > 0
        counts["arp"] += number(packet["arp.opcode"]) > 0
        counts["icmp"] += number(packet["icmp.checksum"]) > 0
        counts["http"] += packet["http.request.method"] not in ("0", "0.0")
        counts["http_bytes"] += number(packet["http.content_length"])
        counts["modbus"] += number(packet["mbtcp.len"]) > 0

        for name in UNIQUE:
            seen[name].add(packet[name])

    return [
        (start, counts | {f"unique_{name}": len(seen[name]) for name in UNIQUE})
        for start, (counts, seen) in windows.items()
    ]


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("packets", type=Path, help="CSV exported by tshark")
    parser.add_argument("output", type=Path, help="JSON lines file to append to")
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--device-type", default="Gateway")
    parser.add_argument("--source-ip", required=True,
                        help="Address of the device that captured the packets")
    parser.add_argument("--timestamp", required=True,
                        help="Capture date and time, ISO format")
    args = parser.parse_args(argv)

    with args.packets.open(encoding="utf-8-sig", newline="") as source:
        windows = summarise(csv.DictReader(source))

    with args.output.open("a", encoding="utf-8") as target:
        for start, counts in windows:
            target.write(json.dumps({
                "timestamp": args.timestamp,
                "device_id": args.device_id,
                "device_type": args.device_type,
                "source_ip": args.source_ip,
                "event_type": "traffic_window",
                "status": "captured",
                "window_start": start,
                **counts,
            }) + "\n")

    print(f"{len(windows)} windows written to {args.output}")


if __name__ == "__main__":
    main()
