"""Fintech Time Bars — session-anchored bar construction.

A small, well-specified, cross-language reference implementation of Time Bars:
aggregating a finalized trade tape into fixed-duration, session-anchored,
left-closed OHLCV bars.

Companion article (canonical): https://thefintechbuilder.com/market-data-engineering/bar-construction/time-bars/
Catalog topic id: D01-F01-A01  (Domain D01 — Market Data Engineering / Family D01-F01 — Bar Construction)
"""

from __future__ import annotations

from .core import BarsValidationError, construct_bars
from .streaming import StreamingBarBuilder
from .yahoo import fetch_yahoo_daily_bars, load_trades

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "BarsValidationError",
    "construct_bars",
    "StreamingBarBuilder",
    "load_trades",
    "fetch_yahoo_daily_bars",
]
