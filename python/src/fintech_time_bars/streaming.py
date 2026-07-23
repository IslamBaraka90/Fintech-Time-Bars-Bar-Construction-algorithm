"""Stateful, streaming Time-Bar builder.

:func:`~fintech_time_bars.core.construct_bars` aggregates a whole trade tape at
once. A live tape needs a builder that accepts one trade at a time and *emits a
bar the moment an interval closes* — which is exactly when the next trade lands
in a later bucket (or the session ends, or the stream is flushed).

``StreamingBarBuilder`` is that object. Feed trades with :meth:`push` (it returns
any bars closed by that trade — usually zero or one); call :meth:`flush` at end
of stream to close the final partial bar. It validates each trade incrementally
with the same contract as the batch kernel and produces byte-identical bars.
"""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from .core import BarsValidationError, _iso, _positive_number, _rounded, _ts

__all__ = ["StreamingBarBuilder"]

_REQUIRED = ("tradeId", "timestamp", "session", "symbol", "price", "volume", "currency")


class StreamingBarBuilder:
    """Incremental session-anchored Time-Bar builder.

    Examples
    --------
    >>> builder = StreamingBarBuilder({
    ...     "intervalSeconds": 60,
    ...     "sessionStarts": {"S1": "2026-01-05T14:30:00.000Z"},
    ... })
    >>> emitted = []
    >>> for trade in tape:            # doctest: +SKIP
    ...     emitted.extend(builder.push(trade))
    >>> emitted.extend(builder.flush())   # doctest: +SKIP
    """

    def __init__(self, config: dict[str, Any]) -> None:
        if not isinstance(config, dict):
            raise BarsValidationError("config must be an object")
        self._interval = _positive_number(config.get("intervalSeconds"), "intervalSeconds")
        starts = config.get("sessionStarts")
        if not isinstance(starts, dict) or not starts:
            raise BarsValidationError("sessionStarts must be a non-empty mapping")
        for session, anchor in starts.items():
            if not isinstance(session, str) or not session or not isinstance(anchor, str):
                raise BarsValidationError("sessionStarts must map non-empty session keys to UTC timestamps")
            _ts(anchor)
        if config.get("emptyBarPolicy", "omit") != "omit":
            raise BarsValidationError("this reference implementation supports emptyBarPolicy='omit' only")
        if "closePartial" in config and not isinstance(config["closePartial"], bool):
            raise BarsValidationError("closePartial must be boolean")
        self._starts = starts
        self._close_partial = bool(config.get("closePartial", True))

        # validation state
        self._prev_time = None
        self._prev_sequence: int | None = None
        self._ids: set[str] = set()
        self._completed_sessions: set[str] = set()
        self._active_session: str | None = None
        self._symbol: str | None = None
        self._currency: str | None = None

        # aggregation state
        self._current: list[dict[str, Any]] = []
        self._session: str | None = None
        self._bucket: int | None = None
        self._bar_count = 0
        self._prev_emitted_session: str | None = None
        self._prev_emitted_bucket: int | None = None
        self._flushed = False

    # -- validation (mirrors the batch _validate, per trade) --------------- #
    def _validate_trade(self, trade: object) -> None:
        if not isinstance(trade, dict) or any(field not in trade for field in _REQUIRED):
            raise BarsValidationError("trade is missing a required field")
        for field in ("tradeId", "timestamp", "session", "symbol", "currency"):
            if not isinstance(trade[field], str) or not trade[field]:
                raise BarsValidationError(f"{field} must be a non-empty string")
        current_time = _ts(trade["timestamp"])
        if self._prev_time is not None and current_time < self._prev_time:
            raise BarsValidationError("trades must be globally ordered by execution event time")
        if self._prev_time is not None and current_time == self._prev_time:
            sequence = trade.get("sequence")
            if (
                isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or self._prev_sequence is None
                or sequence <= self._prev_sequence
            ):
                raise BarsValidationError("equal timestamps require a strictly increasing integer sequence")
        else:
            sequence = trade.get("sequence")
            if sequence is not None and (isinstance(sequence, bool) or not isinstance(sequence, int)):
                raise BarsValidationError("sequence must be an integer when supplied")
        self._prev_time = current_time
        self._prev_sequence = sequence if isinstance(sequence, int) and not isinstance(sequence, bool) else None

        if trade["tradeId"] in self._ids:
            raise BarsValidationError("tradeId must be unique after corrections and cancels are resolved")
        self._ids.add(trade["tradeId"])
        _positive_number(trade["price"], "price")
        _positive_number(trade["volume"], "volume")

        if self._active_session != trade["session"]:
            if self._active_session is not None:
                self._completed_sessions.add(self._active_session)
            if trade["session"] in self._completed_sessions:
                raise BarsValidationError("a session cannot reappear after a later session begins")
            self._active_session = trade["session"]
        if self._active_session not in self._starts:
            raise BarsValidationError("sessionStarts must contain every session")
        if current_time < _ts(self._starts[self._active_session]):
            raise BarsValidationError("trade precedes its declared session anchor")

        self._symbol = trade["symbol"] if self._symbol is None else self._symbol
        self._currency = trade["currency"] if self._currency is None else self._currency
        if trade["symbol"] != self._symbol or trade["currency"] != self._currency:
            raise BarsValidationError("one builder must contain one symbol and one currency")

    def _emit(self, reason: str) -> dict[str, Any] | None:
        if not self._current or self._session is None or self._bucket is None:
            return None
        anchor = _ts(self._starts[self._session])
        start = anchor + timedelta(seconds=self._bucket * self._interval)
        end = start + timedelta(seconds=self._interval)
        prices = [float(t["price"]) for t in self._current]
        volumes = [float(t["volume"]) for t in self._current]
        if self._prev_emitted_session == self._session and self._prev_emitted_bucket is not None:
            empty_before = max(0, self._bucket - self._prev_emitted_bucket - 1)
        else:
            empty_before = self._bucket
        bar = {
            "barIndex": self._bar_count,
            "session": self._session,
            "intervalIndex": self._bucket,
            "startTime": _iso(start),
            "endTime": _iso(end),
            "firstTradeTime": self._current[0]["timestamp"],
            "lastTradeTime": self._current[-1]["timestamp"],
            "open": _rounded(prices[0]),
            "high": _rounded(max(prices)),
            "low": _rounded(min(prices)),
            "close": _rounded(prices[-1]),
            "volume": _rounded(sum(volumes)),
            "dollarValue": _rounded(sum(p * v for p, v in zip(prices, volumes))),
            "tickCount": len(self._current),
            "firstTradeId": self._current[0]["tradeId"],
            "lastTradeId": self._current[-1]["tradeId"],
            "emptyIntervalsBefore": empty_before,
            "closeReason": reason,
        }
        self._bar_count += 1
        self._prev_emitted_session = self._session
        self._prev_emitted_bucket = self._bucket
        self._current = []
        return bar

    def push(self, trade: dict[str, Any]) -> list[dict[str, Any]]:
        """Accept one trade and return any bars it closes (usually 0 or 1)."""
        if self._flushed:
            raise BarsValidationError("cannot push after flush()")
        self._validate_trade(trade)
        emitted: list[dict[str, Any]] = []

        if self._session is not None and trade["session"] != self._session:
            if self._current and self._close_partial:
                bar = self._emit("session_end")
                if bar is not None:
                    emitted.append(bar)
            else:
                self._current = []
            self._session = trade["session"]
            self._bucket = None
        elif self._session is None:
            self._session = trade["session"]

        anchor = _ts(self._starts[self._session])
        offset = (_ts(trade["timestamp"]) - anchor).total_seconds()
        this_bucket = math.floor(offset / self._interval)
        if self._bucket is not None and this_bucket != self._bucket:
            bar = self._emit("interval")
            if bar is not None:
                emitted.append(bar)
        self._bucket = this_bucket
        self._current.append(trade)
        return emitted

    def push_many(self, trades: object) -> list[dict[str, Any]]:
        """Feed an iterable of trades, returning every bar closed along the way."""
        try:
            iterator = iter(trades)  # type: ignore[arg-type]
        except TypeError as error:
            raise BarsValidationError("trades must be an iterable.") from error
        emitted: list[dict[str, Any]] = []
        for trade in iterator:
            emitted.extend(self.push(trade))
        return emitted

    def flush(self) -> list[dict[str, Any]]:
        """Close the final partial bar (if ``closePartial``) and end the stream."""
        self._flushed = True
        if self._current and self._close_partial:
            bar = self._emit("stream_end")
            return [bar] if bar is not None else []
        return []
