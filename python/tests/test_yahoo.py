"""Trade-tape loader and the Yahoo daily-bar view — offline by default.

Time Bars need a trade tape, which Yahoo does not provide, so the offline test
loads a committed synthetic tape. The live test shows Yahoo daily rows already
map onto the bar schema.

    pytest              # offline
    pytest -m live      # also hit Yahoo Finance
"""

from pathlib import Path

import pytest

from fintech_time_bars import construct_bars, load_trades

TAPE = Path(__file__).parent / "fixtures" / "trade_tape.csv"
CONFIG = {
    "intervalSeconds": 60,
    "sessionStarts": {"S1": "2026-01-05T14:30:00.000Z"},
    "emptyBarPolicy": "omit",
    "closePartial": True,
}


def test_load_trades_parses_tape():
    trades = load_trades(TAPE)
    assert len(trades) == 4
    assert trades[0]["tradeId"] == "W1"
    assert trades[0]["price"] == 100.0 and isinstance(trades[0]["price"], float)


def test_construct_bars_over_loaded_tape():
    bars = construct_bars(load_trades(TAPE), CONFIG)
    assert [b["intervalIndex"] for b in bars] == [0, 1, 3]
    assert bars[0]["dollarValue"] == 1505.0


@pytest.mark.live
def test_yahoo_daily_rows_are_time_bars():
    pytest.importorskip("yfinance")
    from fintech_time_bars import fetch_yahoo_daily_bars

    bars = fetch_yahoo_daily_bars("AAPL", period="1mo")
    assert len(bars) > 5
    for bar in bars:
        assert bar["high"] >= bar["low"]
        assert {"open", "high", "low", "close", "volume"} <= bar.keys()
