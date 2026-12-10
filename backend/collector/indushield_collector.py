#!/usr/bin/env python3
"""INDUSHIELD collector: send a factory's logs to the platform, live.

Runs inside the factory, next to the logs. It follows a log file (CSV or
JSON lines, like ``tail -f``) and sends new records in small batches over
HTTPS. Connections go out only: nothing has to be opened into the
factory network. Python 3.10+ standard library only, nothing to install.

    set INDUSHIELD_TOKEN=isk_...          (Windows: $env:INDUSHIELD_TOKEN)
    python indushield_collector.py --url https://platform.example.com \\
        --file C:\\logs\\traffic.csv

- The token is read from INDUSHIELD_TOKEN, not from the command line, so
  it does not show in the process list or shell history.
- What the data is (traffic, IoT, system, authorization) and which
  factory it belongs to are set by the token on the platform.
- Batches that cannot be sent (network down, platform restarting) are kept
  in a spool file next to the log and sent when the connection is back.
- Records the platform rejects (invalid data) are written to a
  ``.rejected.jsonl`` file with the reason, and are not retried.
- When the log file is rotated or truncated, the collector starts again
  from its beginning.
"""

import argparse
import csv
import io
import json
import logging
import os
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


VERSION = "1.0.0"
MAX_BATCH_RECORDS = 500            # platform limit per batch
MAX_SPOOL_RECORDS = 200_000        # keep at most this many unsent records
HEARTBEAT_SECONDS = 60
MAX_BACKOFF_SECONDS = 300

log = logging.getLogger("indushield-collector")


class FatalError(Exception):
    """The collector cannot go on (for example, the token was refused)."""


# ----------------------------------------------------------------- parsing


def parse_value(text: str):
    """CSV cells are text; send numbers as numbers and blanks as empty."""

    text = text.strip()

    if text == "":
        return None

    for convert in (int, float):
        try:
            value = convert(text)
        except ValueError:
            continue
        if convert is float and value != value:  # NaN
            return text
        return value

    return text


class LineParser:
    """Turns new lines of the log into records."""

    def __init__(self, fmt: str):
        self.fmt = fmt
        self.header: list[str] | None = None

    def reset(self) -> None:
        self.header = None

    def parse(self, line: str):
        line = line.rstrip("\r\n")

        if not line.strip():
            return None

        if self.fmt == "jsonl":
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("JSON line is not an object")
            return record

        cells = next(csv.reader(io.StringIO(line)))

        if self.header is None:
            self.header = [cell.strip().lstrip("\ufeff") for cell in cells]
            return None

        if len(cells) != len(self.header):
            raise ValueError(
                f"expected {len(self.header)} columns, got {len(cells)}"
            )

        return {
            name: parse_value(cell) for name, cell in zip(self.header, cells)
        }


class FileFollower:
    """Reads lines appended to a file; survives rotation and truncation."""

    def __init__(self, path: Path, from_start: bool, parser: LineParser):
        self.path = path
        self.parser = parser
        self.handle = None
        self.inode = None
        self.from_start = from_start
        self.pending = ""

    def _open(self) -> bool:
        try:
            self.handle = open(self.path, "r", encoding="utf-8-sig", newline="")
        except FileNotFoundError:
            return False

        self.inode = os.stat(self.path).st_ino
        self.parser.reset()
        self.pending = ""

        if not self.from_start:
            # Skip existing data, but keep the CSV header.
            if self.parser.fmt == "csv":
                header = self.handle.readline()
                if header:
                    self.parser.parse(header)
            self.handle.seek(0, os.SEEK_END)

        # A rotated file is always read from its beginning.
        self.from_start = True
        return True

    def _rotated(self) -> bool:
        try:
            stat = os.stat(self.path)
        except FileNotFoundError:
            return True

        return stat.st_ino != self.inode or stat.st_size < self.handle.tell()

    def read(self) -> list[str]:
        if self.handle is None and not self._open():
            return []

        lines = []

        while True:
            chunk = self.handle.readline()

            if not chunk:
                break

            self.pending += chunk

            if self.pending.endswith("\n"):
                lines.append(self.pending)
                self.pending = ""

        if not lines and self._rotated():
            log.info("Log file was rotated or truncated; reading it again")
            self.handle.close()
            self.handle = None
            self._open()

        return lines


# ----------------------------------------------------------------- sending


class Platform:
    def __init__(self, url: str, token: str, timeout: float = 15.0):
        self.base = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _post(self, path: str, body: dict | None):
        data = json.dumps(body).encode("utf-8") if body is not None else b""
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Sensor-Token": self.token,
                "User-Agent": f"indushield-collector/{VERSION}",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return response.status, json.loads(response.read() or b"{}")

    def send(self, records: list[dict]) -> dict:
        return self._post("/sensors/batches", {"records": records})[1]

    def heartbeat(self) -> None:
        self._post("/sensors/heartbeat", None)


def error_detail(error: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(error.read()).get("detail", error.reason))
    except Exception:
        return str(error.reason)


class Spool:
    """Unsent records, kept on disk so a restart loses nothing."""

    def __init__(self, path: Path):
        self.path = path
        self.records: list[dict] = []

        if path.exists():
            with open(path, encoding="utf-8") as handle:
                self.records = [json.loads(line) for line in handle if line.strip()]
            log.info("Loaded %d unsent records from %s", len(self.records), path)

    def add(self, records: list[dict]) -> None:
        self.records.extend(records)

        if len(self.records) > MAX_SPOOL_RECORDS:
            dropped = len(self.records) - MAX_SPOOL_RECORDS
            self.records = self.records[dropped:]
            log.warning("Spool full: dropped the %d oldest records", dropped)

    def take(self) -> list[dict]:
        return self.records[:MAX_BATCH_RECORDS]

    def done(self, count: int) -> None:
        del self.records[:count]

    def save(self) -> None:
        if not self.records:
            self.path.unlink(missing_ok=True)
            return

        temporary = self.path.with_suffix(".tmp")
        with open(temporary, "w", encoding="utf-8") as handle:
            for record in self.records:
                handle.write(json.dumps(record) + "\n")
        os.replace(temporary, self.path)


class Collector:
    def __init__(self, platform: Platform, follower: FileFollower,
                 spool: Spool, rejected_path: Path, interval: float):
        self.platform = platform
        self.follower = follower
        self.spool = spool
        self.rejected_path = rejected_path
        self.interval = interval
        self.backoff = 0.0
        self.next_attempt = 0.0
        self.last_contact = 0.0
        self.sent = 0
        self.running = True

    def reject(self, records: list[dict], reason: str) -> None:
        with open(self.rejected_path, "a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps({"reason": reason, "record": record}) + "\n")

    def collect(self) -> None:
        for line in self.follower.read():
            try:
                record = self.follower.parser.parse(line)
            except (ValueError, json.JSONDecodeError) as error:
                self.reject([{"line": line.rstrip()}], f"unreadable line: {error}")
                continue

            if record is not None:
                self.spool.add([record])

    def _wait_longer(self, seconds: float | None = None) -> None:
        self.backoff = min(MAX_BACKOFF_SECONDS, max(self.interval, self.backoff * 2))
        self.next_attempt = time.monotonic() + (seconds or self.backoff)

    def flush(self) -> None:
        """Send waiting records; on failure keep them and back off."""

        while self.spool.records and time.monotonic() >= self.next_attempt:
            batch = self.spool.take()

            try:
                result = self.platform.send(batch)

            except urllib.error.HTTPError as error:
                detail = error_detail(error)

                if error.code in (401, 403):
                    raise FatalError(f"Platform refused the token: {detail}")

                if error.code in (400, 413, 422):
                    # The data itself is wrong: retrying cannot help.
                    log.error("Batch rejected (%s): %s", error.code, detail)
                    self.reject(batch, detail)
                    self.spool.done(len(batch))
                    continue

                retry = error.headers.get("Retry-After") if error.headers else None
                log.warning("Platform busy (%s); will retry", error.code)
                self._wait_longer(float(retry) if retry and retry.isdigit() else None)
                return

            except (urllib.error.URLError, OSError, TimeoutError) as error:
                log.warning("Cannot reach the platform (%s); keeping %d records",
                            getattr(error, "reason", error), len(self.spool.records))
                self._wait_longer()
                return

            self.spool.done(len(batch))
            self.sent += len(batch)
            self.backoff = 0.0
            self.last_contact = time.monotonic()
            log.info("Sent %d records (analysis: %s)", len(batch),
                     result.get("analysis", "?"))

    def heartbeat_if_idle(self) -> None:
        if time.monotonic() - self.last_contact < HEARTBEAT_SECONDS:
            return

        try:
            self.platform.heartbeat()
            self.last_contact = time.monotonic()
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise FatalError(f"Platform refused the token: {error_detail(error)}")
            log.warning("Heartbeat failed (%s)", error.code)
        except (urllib.error.URLError, OSError, TimeoutError):
            log.warning("Heartbeat failed: platform unreachable")

    def run(self) -> None:
        log.info("Following %s, sending to %s", self.follower.path, self.platform.base)

        try:
            while self.running:
                self.collect()
                self.flush()
                self.heartbeat_if_idle()
                self.spool.save()
                time.sleep(self.interval)

            # Last attempt on the way out.
            self.collect()
            self.flush()
        finally:
            # Whatever was not sent stays in the spool for the next run.
            self.spool.save()
        log.info("Stopped. Sent %d records; %d waiting in the spool.",
                 self.sent, len(self.spool.records))


# ----------------------------------------------------------------- startup


def check_url(url: str, allow_http: bool) -> str:
    parsed = urllib.parse.urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FatalError("--url must look like https://platform.example.com")

    if parsed.scheme == "http" and not (local or allow_http):
        raise FatalError("Refusing to send the token over plain HTTP; use https:// "
                         "(or --allow-http on a trusted test network)")

    return url


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", required=True, help="Platform address")
    parser.add_argument("--file", required=True, type=Path, help="Log file to follow")
    parser.add_argument("--format", choices=("csv", "jsonl"),
                        help="Log format (default: from the file extension)")
    parser.add_argument("--interval", type=float, default=5.0,
                        help="Seconds between sends (default 5)")
    parser.add_argument("--from-start", action="store_true",
                        help="Also send the records already in the file")
    parser.add_argument("--allow-http", action="store_true",
                        help="Allow plain HTTP to a non-local address (testing only)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    try:
        token = os.environ.get("INDUSHIELD_TOKEN", "").strip()
        if not token:
            raise FatalError("Set the INDUSHIELD_TOKEN environment variable first")

        url = check_url(args.url, args.allow_http)
        fmt = args.format or ("jsonl" if args.file.suffix.lower() in (".jsonl", ".json", ".ndjson") else "csv")
        interval = min(max(args.interval, 1.0), 300.0)

        collector = Collector(
            platform=Platform(url, token),
            follower=FileFollower(args.file, args.from_start, LineParser(fmt)),
            spool=Spool(args.file.with_name(args.file.name + ".spool.jsonl")),
            rejected_path=args.file.with_name(args.file.name + ".rejected.jsonl"),
            interval=interval,
        )

        def stop(*_):
            collector.running = False

        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)

        collector.run()
        return 0

    except FatalError as error:
        log.error("%s", error)
        return 2


if __name__ == "__main__":
    sys.exit(main())
