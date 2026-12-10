"""Tests for the factory collector program (no network needed)."""

import io
import json
import urllib.error
from email.message import Message

import pytest

from collector import indushield_collector as collector


# ---------------------------------------------------------------- parsing


@pytest.mark.parametrize(
    "text, expected",
    [("12", 12), ("0.5", 0.5), (" ", None), ("TCP", "TCP"), ("nan", "nan"),
     ("10.0.0.5", "10.0.0.5")],
)
def test_parse_value(text, expected):
    assert collector.parse_value(text) == expected


def test_csv_parser_uses_the_header():
    parser = collector.LineParser("csv")

    assert parser.parse("﻿timestamp,source_ip,packet_count\n") is None
    assert parser.parse('2026-12-10T10:00:00,10.0.0.5,"12"\n') == {
        "timestamp": "2026-12-10T10:00:00",
        "source_ip": "10.0.0.5",
        "packet_count": 12,
    }
    assert parser.parse("\n") is None

    with pytest.raises(ValueError):
        parser.parse("only,two\n")


def test_jsonl_parser():
    parser = collector.LineParser("jsonl")

    assert parser.parse('{"a": 1}\n') == {"a": 1}

    with pytest.raises(ValueError):
        parser.parse("[1, 2]\n")


# ---------------------------------------------------------------- following


def test_follower_reads_new_lines_only(tmp_path):
    log = tmp_path / "traffic.csv"
    log.write_text("timestamp,value\nold,1\n", encoding="utf-8")

    follower = collector.FileFollower(log, False, collector.LineParser("csv"))

    assert follower.read() == []

    with open(log, "a", encoding="utf-8") as handle:
        handle.write("new,2\npartial")

    lines = follower.read()
    assert [follower.parser.parse(line) for line in lines] == [
        {"timestamp": "new", "value": 2}
    ]

    # A partial line is kept until its end arrives.
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(",3\n")

    assert follower.parser.parse(follower.read()[0]) == {
        "timestamp": "partial", "value": 3
    }


def test_follower_restarts_after_truncation(tmp_path):
    log = tmp_path / "events.jsonl"
    log.write_text('{"n": 1}\n{"n": 2}\n', encoding="utf-8")

    follower = collector.FileFollower(log, True, collector.LineParser("jsonl"))
    assert len(follower.read()) == 2

    log.write_text('{"n": 3}\n', encoding="utf-8")  # rotated: smaller file

    follower.read()  # notices the truncation
    assert [follower.parser.parse(line) for line in follower.read()] == [{"n": 3}]


def test_missing_file_is_waited_for(tmp_path):
    follower = collector.FileFollower(
        tmp_path / "later.jsonl", True, collector.LineParser("jsonl")
    )

    assert follower.read() == []


# ---------------------------------------------------------------- spool


def test_spool_survives_a_restart(tmp_path):
    path = tmp_path / "x.spool.jsonl"

    spool = collector.Spool(path)
    spool.add([{"n": 1}, {"n": 2}])
    spool.save()

    assert collector.Spool(path).records == [{"n": 1}, {"n": 2}]

    spool.done(2)
    spool.save()
    assert not path.exists()


def test_spool_drops_the_oldest_when_full(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "MAX_SPOOL_RECORDS", 3)
    spool = collector.Spool(tmp_path / "s.jsonl")

    spool.add([{"n": n} for n in range(5)])

    assert spool.records == [{"n": 2}, {"n": 3}, {"n": 4}]


# ---------------------------------------------------------------- sending


def http_error(code, detail="nope", retry_after=None):
    headers = Message()
    if retry_after:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        "http://x/sensors/batches", code, "error", headers,
        io.BytesIO(json.dumps({"detail": detail}).encode()),
    )


class FakePlatform:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.batches = []
        self.base = "http://platform"

    def send(self, records):
        outcome = self.outcomes.pop(0) if self.outcomes else None
        if isinstance(outcome, Exception):
            raise outcome
        self.batches.append(records)
        return {"analysis": "queued"}

    def heartbeat(self):
        pass


def make_collector(tmp_path, platform, records):
    spool = collector.Spool(tmp_path / "s.jsonl")
    spool.add(records)
    return collector.Collector(
        platform=platform,
        follower=collector.FileFollower(
            tmp_path / "none.csv", True, collector.LineParser("csv")
        ),
        spool=spool,
        rejected_path=tmp_path / "rejected.jsonl",
        interval=1.0,
    )


def test_sends_in_batches_of_the_platform_limit(tmp_path):
    platform = FakePlatform([])
    run = make_collector(tmp_path, platform, [{"n": n} for n in range(1200)])

    run.flush()

    assert [len(batch) for batch in platform.batches] == [500, 500, 200]
    assert run.spool.records == []
    assert run.sent == 1200


def test_network_failure_keeps_records_and_backs_off(tmp_path):
    platform = FakePlatform([urllib.error.URLError("down")])
    run = make_collector(tmp_path, platform, [{"n": 1}])

    run.flush()

    assert run.spool.records == [{"n": 1}]
    assert run.backoff >= 1.0

    run.flush()  # still backing off: nothing is sent
    assert platform.batches == []


def test_busy_platform_respects_retry_after(tmp_path):
    platform = FakePlatform([http_error(429, retry_after="30")])
    run = make_collector(tmp_path, platform, [{"n": 1}])

    run.flush()

    assert run.spool.records == [{"n": 1}]
    assert run.next_attempt - collector.time.monotonic() > 25


def test_rejected_data_is_set_aside(tmp_path):
    platform = FakePlatform([http_error(422, "Record 1: bad"), None])
    run = make_collector(tmp_path, platform, [{"n": 1}])

    run.flush()

    assert run.spool.records == []
    rejected = [json.loads(line) for line in (tmp_path / "rejected.jsonl").open()]
    assert rejected == [{"reason": "Record 1: bad", "record": {"n": 1}}]


def test_refused_token_stops_the_collector(tmp_path):
    platform = FakePlatform([http_error(401, "Invalid sensor token")])
    run = make_collector(tmp_path, platform, [{"n": 1}])

    with pytest.raises(collector.FatalError):
        run.flush()

    assert run.spool.records == [{"n": 1}]  # nothing is lost


# ---------------------------------------------------------------- startup


@pytest.mark.parametrize(
    "url, allow_http, ok",
    [
        ("https://platform.example.com", False, True),
        ("http://127.0.0.1:8000", False, True),
        ("http://platform.example.com", False, False),
        ("http://platform.example.com", True, True),
        ("ftp://platform", False, False),
    ],
)
def test_url_check(url, allow_http, ok):
    if ok:
        assert collector.check_url(url, allow_http) == url
    else:
        with pytest.raises(collector.FatalError):
            collector.check_url(url, allow_http)


def test_token_is_required(monkeypatch, tmp_path):
    monkeypatch.delenv("INDUSHIELD_TOKEN", raising=False)

    code = collector.main(
        ["--url", "https://p.example.com", "--file", str(tmp_path / "a.csv")]
    )

    assert code == 2
