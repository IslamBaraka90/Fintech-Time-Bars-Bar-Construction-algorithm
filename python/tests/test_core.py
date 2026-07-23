"""Exactness and contract tests for Time Bars.

The worked-example tape (config + 4 trades) yields exactly three bars; both
language suites assert them, which is the cross-language parity anchor.
"""

import json
from pathlib import Path

import pytest

from fintech_time_bars import BarsValidationError, construct_bars

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "worked_example.json").read_text())
CONFIG = FIXTURE["config"]
TRADES = FIXTURE["trades"]


def test_worked_example_bars_are_exact():
    bars = construct_bars(TRADES, CONFIG)
    assert len(bars) == 3

    b0, b1, b2 = bars
    # Interval 0: W1 + W2 (left-closed; W2 at 14:30:59.999 is still in bucket 0).
    assert (b0["intervalIndex"], b0["open"], b0["high"], b0["low"], b0["close"]) == (0, 100.0, 101.0, 100.0, 101.0)
    assert b0["volume"] == 15.0 and b0["dollarValue"] == 1505.0 and b0["tickCount"] == 2
    assert b0["closeReason"] == "interval" and b0["emptyIntervalsBefore"] == 0

    # W3 is exactly on the boundary (14:31:00.000) -> starts interval 1.
    assert b1["intervalIndex"] == 1 and b1["close"] == 99.0 and b1["volume"] == 8.0

    # Interval 2 is empty and omitted; W4 enters interval 3 with emptyIntervalsBefore = 1.
    assert b2["intervalIndex"] == 3 and b2["emptyIntervalsBefore"] == 1
    assert b2["closeReason"] == "stream_end"  # only because closePartial=true


def test_empty_trades_returns_empty():
    assert construct_bars([], CONFIG) == []


def test_close_partial_false_drops_the_final_partial():
    config = {**CONFIG, "closePartial": False}
    bars = construct_bars(TRADES, config)
    # The last (partial) bar is not emitted; the two completed interval bars remain.
    assert [b["intervalIndex"] for b in bars] == [0, 1]


def test_bar_boundaries_are_left_closed_right_open():
    bars = construct_bars(TRADES, CONFIG)
    assert bars[0]["startTime"] == "2026-01-05T14:30:00.000Z"
    assert bars[0]["endTime"] == "2026-01-05T14:31:00.000Z"  # W3 at exactly this instant is in bar 1


def test_rejects_unordered_trades():
    reversed_trades = list(reversed(TRADES))
    with pytest.raises(BarsValidationError):
        construct_bars(reversed_trades, CONFIG)


def test_rejects_duplicate_trade_id():
    dupe = [TRADES[0], {**TRADES[1], "tradeId": "W1"}]
    with pytest.raises(BarsValidationError):
        construct_bars(dupe, CONFIG)


def test_rejects_non_positive_price():
    bad = [{**TRADES[0], "price": 0}]
    with pytest.raises(BarsValidationError):
        construct_bars(bad, CONFIG)


def test_rejects_mixed_symbol():
    mixed = [TRADES[0], {**TRADES[1], "symbol": "OTHER"}]
    with pytest.raises(BarsValidationError):
        construct_bars(mixed, CONFIG)


def test_rejects_bad_timestamp_format():
    bad = [{**TRADES[0], "timestamp": "2026-01-05 14:30:00"}]
    with pytest.raises(BarsValidationError):
        construct_bars(bad, CONFIG)


def test_rejects_missing_session_anchor():
    config = {**CONFIG, "sessionStarts": {"OTHER": CONFIG["sessionStarts"]["S1"]}}
    with pytest.raises(BarsValidationError):
        construct_bars(TRADES, config)
