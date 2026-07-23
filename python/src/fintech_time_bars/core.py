"""Session-anchored, left-closed Time Bars.

Faithful to the reference algorithm published at The Fintech Builder (topic
``D01-F01-A01``). Given a finalized, globally ordered stream of eligible trades,
:func:`construct_bars` aggregates them into fixed-duration OHLCV bars anchored to
each session's start:

    k(t) = floor((t - anchor_s) / interval)
    interval I_(s,k) = [anchor_s + k*interval, anchor_s + (k+1)*interval)

Bars are **left-closed / right-open**: a trade exactly on a boundary starts the
next bar. Empty intervals are omitted (their count is recorded on the next bar's
``emptyIntervalsBefore``). This function does not repair corrections, infer
sessions, or manufacture empty bars — it validates strictly and aggregates in
O(n).
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any

__all__ = ["BarsValidationError", "construct_bars"]

UTC_MILLISECOND = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


class BarsValidationError(ValueError):
    """Raised when trades or config violate the Time Bars contract."""


def _ts(value: object) -> datetime:
    if not isinstance(value, str) or not UTC_MILLISECOND.fullmatch(value):
        raise BarsValidationError("timestamp must use YYYY-MM-DDTHH:mm:ss.sssZ")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError as exc:
        raise BarsValidationError("timestamp must be a valid UTC instant") from exc


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _positive_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BarsValidationError(f"{name} must be a finite positive number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise BarsValidationError(f"{name} must be a finite positive number")
    return number


def _validate(trades: object, config: object) -> tuple[float, dict[str, str]]:
    if not isinstance(trades, list):
        raise BarsValidationError("trades must be a list")
    if not isinstance(config, dict):
        raise BarsValidationError("config must be an object")
    interval = _positive_number(config.get("intervalSeconds"), "intervalSeconds")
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

    previous_time: datetime | None = None
    previous_sequence: int | None = None
    ids: set[str] = set()
    completed_sessions: set[str] = set()
    active_session: str | None = None
    symbol: str | None = None
    currency: str | None = None
    required = ("tradeId", "timestamp", "session", "symbol", "price", "volume", "currency")

    for trade in trades:
        if not isinstance(trade, dict) or any(field not in trade for field in required):
            raise BarsValidationError("trade is missing a required field")
        for field in ("tradeId", "timestamp", "session", "symbol", "currency"):
            if not isinstance(trade[field], str) or not trade[field]:
                raise BarsValidationError(f"{field} must be a non-empty string")
        current_time = _ts(trade["timestamp"])
        if previous_time is not None and current_time < previous_time:
            raise BarsValidationError("trades must be globally ordered by execution event time")
        if previous_time is not None and current_time == previous_time:
            sequence = trade.get("sequence")
            if (
                isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or previous_sequence is None
                or sequence <= previous_sequence
            ):
                raise BarsValidationError("equal timestamps require a strictly increasing integer sequence")
        else:
            sequence = trade.get("sequence")
            if sequence is not None and (isinstance(sequence, bool) or not isinstance(sequence, int)):
                raise BarsValidationError("sequence must be an integer when supplied")
        previous_time = current_time
        previous_sequence = sequence if isinstance(sequence, int) and not isinstance(sequence, bool) else None

        if trade["tradeId"] in ids:
            raise BarsValidationError("tradeId must be unique after corrections and cancels are resolved")
        ids.add(trade["tradeId"])
        _positive_number(trade["price"], "price")
        _positive_number(trade["volume"], "volume")

        if active_session != trade["session"]:
            if active_session is not None:
                completed_sessions.add(active_session)
            if trade["session"] in completed_sessions:
                raise BarsValidationError("a session cannot reappear after a later session begins")
            active_session = trade["session"]
        if active_session not in starts:
            raise BarsValidationError("sessionStarts must contain every session")
        if current_time < _ts(starts[active_session]):
            raise BarsValidationError("trade precedes its declared session anchor")

        symbol = trade["symbol"] if symbol is None else symbol
        currency = trade["currency"] if currency is None else currency
        if trade["symbol"] != symbol or trade["currency"] != currency:
            raise BarsValidationError("one construct_bars call must contain one symbol and one currency")
    return interval, starts


def _rounded(value: float) -> float:
    return round(value, 8)


def construct_bars(trades: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Aggregate eligible trades into session-relative Time Bars in O(n) time."""
    interval_seconds, session_starts = _validate(trades, config)
    if not trades:
        return []

    result: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    session: str | None = None
    bucket: int | None = None
    previous_emitted_session: str | None = None
    previous_emitted_bucket: int | None = None

    def bounds(for_session: str, for_bucket: int) -> tuple[datetime, datetime]:
        anchor = _ts(session_starts[for_session])
        start = anchor + timedelta(seconds=for_bucket * interval_seconds)
        return start, start + timedelta(seconds=interval_seconds)

    def emit(reason: str) -> None:
        nonlocal current, previous_emitted_session, previous_emitted_bucket
        if not current or session is None or bucket is None:
            return
        start, end = bounds(session, bucket)
        prices = [float(trade["price"]) for trade in current]
        volumes = [float(trade["volume"]) for trade in current]
        if previous_emitted_session == session and previous_emitted_bucket is not None:
            empty_before = max(0, bucket - previous_emitted_bucket - 1)
        else:
            empty_before = bucket
        result.append(
            {
                "barIndex": len(result),
                "session": session,
                "intervalIndex": bucket,
                "startTime": _iso(start),
                "endTime": _iso(end),
                "firstTradeTime": current[0]["timestamp"],
                "lastTradeTime": current[-1]["timestamp"],
                "open": _rounded(prices[0]),
                "high": _rounded(max(prices)),
                "low": _rounded(min(prices)),
                "close": _rounded(prices[-1]),
                "volume": _rounded(sum(volumes)),
                "dollarValue": _rounded(sum(price * volume for price, volume in zip(prices, volumes))),
                "tickCount": len(current),
                "firstTradeId": current[0]["tradeId"],
                "lastTradeId": current[-1]["tradeId"],
                "emptyIntervalsBefore": empty_before,
                "closeReason": reason,
            }
        )
        previous_emitted_session = session
        previous_emitted_bucket = bucket
        current = []

    for trade in trades:
        if session is not None and trade["session"] != session:
            if current and config.get("closePartial", True):
                emit("session_end")
            else:
                current = []
            session = trade["session"]
            bucket = None
        elif session is None:
            session = trade["session"]

        anchor = _ts(session_starts[session])
        offset = (_ts(trade["timestamp"]) - anchor).total_seconds()
        this_bucket = math.floor(offset / interval_seconds)
        if bucket is not None and this_bucket != bucket:
            emit("interval")
        bucket = this_bucket
        current.append(trade)

    if current and config.get("closePartial", True):
        emit("stream_end")
    return result
