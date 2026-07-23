"""Market-data helpers, including Yahoo Finance (network-optional).

Time Bars are built from a **trade tape** (individual executions), which Yahoo
Finance does not provide — Yahoo already serves *aggregated* daily/interval bars.
So this module gives you two honest paths:

* :func:`load_trades` — read a trade tape from CSV for the construction path,
  used by the offline tests (a committed synthetic tape).
* :func:`fetch_yahoo_daily_bars` — download Yahoo's *already-aggregated* daily
  bars and reshape them into this package's bar dicts. This is the teaching view
  "a Yahoo daily row **is** a 1-day time bar", not construction from ticks.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

__all__ = ["load_trades", "fetch_yahoo_daily_bars"]

_TRADE_FIELDS = ("tradeId", "timestamp", "session", "symbol", "currency")


def load_trades(csv_path: str | Path) -> list[dict[str, Any]]:
    """Read a trade tape from CSV into trade dicts for :func:`construct_bars`.

    Expected columns: ``tradeId,timestamp,session,symbol,price,volume,currency``
    and an optional integer ``sequence``. ``price`` / ``volume`` become floats;
    ``sequence`` becomes an int when present.
    """
    with open(csv_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    trades: list[dict[str, Any]] = []
    for row in rows:
        trade: dict[str, Any] = {field: row[field] for field in _TRADE_FIELDS if field in row}
        trade["price"] = float(row["price"])
        trade["volume"] = float(row["volume"])
        if row.get("sequence") not in (None, ""):
            trade["sequence"] = int(row["sequence"])
        trades.append(trade)
    return trades


def fetch_yahoo_daily_bars(symbol: str, *, period: str = "1mo") -> list[dict[str, Any]]:
    """Download Yahoo daily bars and reshape them as 1-day time bars.

    Yahoo returns *already-aggregated* OHLCV rows, so each row is exactly a
    one-day time bar — there are no ticks to construct from. This shows how a
    Yahoo daily row maps onto this package's bar schema. Requires the optional
    ``yfinance`` dependency (``pip install "fintech-time-bars[yahoo]"``).
    """
    try:
        import yfinance  # type: ignore
    except ModuleNotFoundError as error:  # pragma: no cover - env dependent
        raise ModuleNotFoundError(
            "fetch_yahoo_daily_bars requires the optional 'yfinance' dependency. "
            'Install it with: pip install "fintech-time-bars[yahoo]"'
        ) from error

    frame = yfinance.download(symbol, period=period, interval="1d", auto_adjust=False, progress=False)
    bars: list[dict[str, Any]] = []
    for index, (timestamp, row) in enumerate(frame.iterrows()):
        start = str(timestamp)[:10] + "T00:00:00.000Z"
        bars.append(
            {
                "barIndex": index,
                "session": str(timestamp)[:10],
                "intervalIndex": index,
                "startTime": start,
                "endTime": start,  # a Yahoo row carries no intraday span
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "volume": float(row["Volume"]),
                "closeReason": "interval",
            }
        )
    return bars
