"""StreamingBarBuilder must produce byte-identical bars to the batch kernel."""

import json
from pathlib import Path

import pytest

from fintech_time_bars import BarsValidationError, StreamingBarBuilder, construct_bars

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "worked_example.json").read_text())
CONFIG = FIXTURE["config"]
TRADES = FIXTURE["trades"]


def _stream(trades, config):
    builder = StreamingBarBuilder(config)
    emitted = builder.push_many(trades)
    emitted.extend(builder.flush())
    return emitted


def test_streaming_matches_batch():
    assert _stream(TRADES, CONFIG) == construct_bars(TRADES, CONFIG)


def test_streaming_matches_batch_close_partial_false():
    config = {**CONFIG, "closePartial": False}
    assert _stream(TRADES, config) == construct_bars(TRADES, config)


def test_push_emits_bar_on_interval_boundary():
    builder = StreamingBarBuilder(CONFIG)
    assert builder.push(TRADES[0]) == []          # opens interval 0
    assert builder.push(TRADES[1]) == []          # still interval 0
    closed = builder.push(TRADES[2])              # W3 opens interval 1 -> closes interval 0
    assert len(closed) == 1 and closed[0]["intervalIndex"] == 0


def test_flush_closes_final_partial():
    builder = StreamingBarBuilder(CONFIG)
    builder.push_many(TRADES)
    final = builder.flush()
    assert len(final) == 1 and final[0]["closeReason"] == "stream_end"


def test_cannot_push_after_flush():
    builder = StreamingBarBuilder(CONFIG)
    builder.push_many(TRADES)
    builder.flush()
    with pytest.raises(BarsValidationError):
        builder.push(TRADES[0])


def test_streaming_validates_incrementally():
    builder = StreamingBarBuilder(CONFIG)
    builder.push(TRADES[0])
    with pytest.raises(BarsValidationError):
        builder.push({**TRADES[1], "tradeId": "W1"})  # duplicate id
